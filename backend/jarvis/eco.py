"""Quita del micrófono lo que está sonando por el altavoz.

El navegador ya cancela el eco, pero con altavoces fuertes deja restos y JARVIS se oía a sí mismo. Como la interfaz manda, junto a cada trozo del
micrófono, lo que sonaba en ese instante, aquí se aprende cómo llega el altavoz al micrófono (retraso, sala, volumen) y se resta.
Es un filtro de Kalman en frecuencia por bloques: no se estropea cuando Albert habla encima, que es justo cuando hace falta.
"""
import collections

import numpy as np

B = 640             # 40 ms a 16 kHz
PARTS = 13          # 520 ms: el retraso de los altavoces, el del micrófono y la sala
KEEP = 0.99         # cuánto se fía de lo aprendido de un bloque al siguiente
FLOOR, HARD = 0.01, 8.0
SURE = 90             # a partir de aquí no puede ser solo el altavoz: hacen falta al menos dos trozos, uno suelto es un golpe o un chasquido
LEARNT = 25           # un segundo oyendo el altavoz: antes no sabe distinguirlo
LEAK: dict = {}
ROOM: dict = {}     # lo aprendido con cada equipo: la siguiente conversación empieza sabiéndolo


class Eco:
    def __init__(self, who=None):
        n = B + 1
        self.who = who
        self.x = np.zeros((PARTS, n), np.complex64)                 # lo que ha sonado, lo más nuevo primero
        self.w = ROOM[who].copy() if who in ROOM else np.zeros((PARTS, n), np.complex64)        # cómo llega
        self.p = np.full((PARTS, n), 0.1, np.float32)              # cuánto duda de cada parte
        self.old, self.noise, self.still = np.zeros(B, np.float32), None, PARTS + 1
        self.floor = 1.0
        self.over, self.recent = 0.0, collections.deque([0.0] * 8, 8)     # cuánto más fuerte que un eco ha sonado cada trozo
        self.known = 99 if who in ROOM else 0                       # bloques con el altavoz sonando: al principio aún no sabe qué es eco
        self.leak, self.gain = LEAK.get(who, 1.0), 1.0              # qué parte del eco se escapa, y a cuánto se deja pasar el micrófono

    def __call__(self, mic, ref):
        """Trozos de 16 bits del mismo largo, múltiplo de 40 ms. Devuelve el micrófono sin el altavoz."""
        m, r = mic.astype(np.float32) / 32768, ref.astype(np.float32) / 32768
        out = np.concatenate([self._block(m[k:k + B], r[k:k + B]) for k in range(0, len(m), B)])
        self.recent.append(max(0.0, min(140.0, self.over) - 60) if self.known >= LEARNT and self.over else 0.0)
        return (out * 32768).clip(-32768, 32767).astype(np.int16)

    @property
    def near(self):
        """¿Está hablando alguien por encima del altavoz? No mira las palabras, solo la fuerza con que llega."""
        return sum(self.recent) >= SURE

    def _block(self, y, r):
        far = np.abs(r).max() > 1e-4
        self.known, self.still = self.known + far, 0 if far else self.still + 1
        self.x = np.roll(self.x, 1, 0)
        self.x[0] = np.fft.rfft(np.concatenate([self.old, r]))
        self.old = r
        if self.still > PARTS:       # no suena nada ni queda cola: el micrófono pasa tal cual
            self.over = 0.0
            return y
        mine = np.fft.irfft((self.x * self.w).sum(0))[B:].astype(np.float32)
        e = y - mine
        E = np.fft.rfft(np.concatenate([np.zeros(B, np.float32), e]))
        now, power = np.abs(E).astype(np.float32) ** 2, np.abs(self.x) ** 2
        self.noise = now if self.noise is None else .5 * self.noise + .5 * now
        k = self.p / ((self.p * power).sum(0) + self.noise + 1e-6)
        g = np.fft.irfft(k * np.conj(self.x) * E, axis=1)
        g[:, B:] = 0
        self.w += np.fft.rfft(g, axis=1)
        self.p = (KEEP ** 2 * (1 - .5 * k * power) * self.p + (1 - KEEP ** 2) * np.abs(self.w) ** 2 + 1e-9).astype(np.float32)
        if self.who:
            ROOM[self.who], LEAK[self.who] = self.w, self.leak
        if (e ** 2).sum() > (y ** 2).sum():         # aprendiendo aún: que nunca empeore
            e = y
        return self._hush(e, mine)

    def _hush(self, e, mine):
        """Lo poco que se escapa se baja del todo. Se aprende cuánto suele escaparse; si llega bastante más, es que habla alguien y pasa entero."""
        got, echo = float((e ** 2).sum()) + 1e-9, float((mine ** 2).sum())
        self.floor = min(got, self.floor * 1.005)       # el silencio de la sala
        if echo > 1e-5:
            ratio = got / echo
            self.leak = max(0.015, self.leak + .1 * (ratio - self.leak) if ratio < self.leak else min(1.0, self.leak * 1.01))
        self.over = got / (self.leak * echo + 1e-7) if got > 6 * self.floor else 0.0      # cuántas veces más fuerte que lo que suele escaparse
        old, self.gain = self.gain, max(FLOOR, 1 - HARD * self.leak * echo / got) ** .5
        return e * np.linspace(old, self.gain, len(e), dtype=np.float32)
