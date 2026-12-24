"""Que atienda a Albert y no a la tele. Con vectores de mentira: el modelo de verdad se prueba en el PC."""
import base64

import numpy as np
import pytest

from jarvis import db, live, quien, voice

RATE = 16000


@pytest.fixture(autouse=True)
def model(monkeypatch):
    """Cada «voz» es un tono: la huella es su frecuencia."""
    old = db.get_setting("voice")

    def vec(x):
        v = np.zeros(64, np.float32)
        f = np.abs(np.fft.rfft(np.asarray(x, np.float32)))
        v[min(63, int(np.argmax(f) * RATE / len(x) / 50))] = 1
        return v
    monkeypatch.setattr(quien, "_vec", vec)
    monkeypatch.setattr(quien, "ready", lambda: True)
    quien.forget()
    yield
    quien.forget()
    db.set_setting("voice", old)


def say(hz, sec=2.5, amp=6000):
    t = np.arange(int(RATE * sec)) / RATE
    x = amp * np.sin(2 * np.pi * hz * t) * (.7 + .3 * np.sin(2 * np.pi * 3 * t))
    return np.concatenate([np.zeros(4000), x, np.zeros(4000)]).astype(np.int16)


def test_off_until_taught():
    assert not quien.on() and quien.his(say(900))


def test_tells_him_from_others():
    quien.learn([say(210), say(212), say(208)])
    db.set_setting("voice", {**db.get_setting("voice"), "only_me": True})
    assert quien.his(say(210)) and not quien.his(say(900))
    assert quien.his(say(900, .5))      # demasiado corto para saberlo
    quien.forget()
    assert quien.his(say(900)) and not quien.known() and not db.get_setting("voice")["only_me"]


def test_bad_lessons_are_refused():
    with pytest.raises(ValueError, match="misma persona"):
        quien.learn([say(210), say(900), say(1500)])
    with pytest.raises(ValueError, match="tres frases"):
        quien.learn([say(210, .4)] * 3)
    assert not quien.known()


def test_a_broken_model_does_not_leave_him_talking_alone(monkeypatch):
    quien.learn([say(210)] * 3)
    db.set_setting("voice", {**db.get_setting("voice"), "only_me": True})
    monkeypatch.setattr(quien, "_vec", lambda x: 1 / 0)
    assert quien.his(say(900)) and "ZeroDivision" in quien._m.pop("bad")


def test_endpoint(api):
    b = lambda x: base64.b64encode(x.tobytes()).decode()  # noqa: E731
    assert api.post("/api/voice/who", json={"takes": [b(say(210)), b(say(900)), b(say(300))]}).status_code == 422
    assert api.post("/api/voice/who", json={"takes": ["no es base64"] * 3}).status_code == 422
    assert api.post("/api/voice/who", json={"takes": [b(say(210))] * 3}).status_code == 200
    assert api.get("/api/voice").json()["who"] == {"ready": True, "known": True} and db.get_setting("voice")["only_me"]
    assert api.delete("/api/voice/who").status_code == 200 and not quien.known()


def test_conversation_ignores_the_tv(monkeypatch):
    import asyncio
    quien.learn([say(210)] * 3)
    db.set_setting("voice", {**db.get_setting("voice"), "only_me": True})
    heard, sent = [], []

    class Ear:
        on, text, buf = False, "", []

        def feed(self, x):
            return [("final", self.says)]

    async def go():
        t = live.Talk.__new__(live.Talk)
        t.ear, t.deaf, t.playing, t.ducked, t.sent, t.pool, t.approval = Ear(), False, False, False, [], None, None

        async def h(x):
            heard.append(x)

        async def s(k, **d):
            sent.append((k, d))
        t.heard, t.send = h, s
        for hz, words in ((900, "y ahora las noticias"), (900, "deja de escucharme"), (210, "qué tiempo hace")):
            t.ear.clip, t.ear.says = [say(hz)], words
            await t._audio(np.zeros(voice.CHUNK, np.int16).tobytes())
    asyncio.run(go())
    assert heard == ["deja de escucharme", "qué tiempo hace"] and [k for k, _ in sent] == ["partial"] and "voz" in sent[0][1]["text"]
