"""El oído: su nombre, las órdenes al micrófono, y una conversación que no espera a que acabe el trabajo."""
import asyncio
from types import SimpleNamespace

import pytest

from jarvis import live, mind, voice


# Tal como lo escribe el reconocedor con cinco voces distintas.
@pytest.mark.parametrize("text,rest", [
    ("Jarvis.", ""), ("Yar Vis.", ""), ("Hey Darvis", ""), ("Y Arvis, silencio.", "silencio"), ("Yarvis, deja de escuchar.", "deja de escuchar"),
    ("Y Jarvis, silencio.", "silencio"), ("Oye, Arvis qué hora es.", "qué hora es"), ("¿Oye Yarvis? ¿Qué hora es?", "Qué hora es?"), ("Para Jarris.", "Para"), ("Jarvis Revisa mi ordenador", "Revisa mi ordenador"),
    ("¿Qué hora es, Jarvis?", "Qué hora es"),
    ("Oye Jarbits, abre el navegador", "abre el navegador"), ("Hoy es Jarvis, abre", "abre"), ("Hoy a Jarvis abre el navegador.", "abre el navegador"), ("Ya vis.", ""), ("Karvis, escucha.", "escucha"), ("Carvis deja de escuchar.", "deja de escuchar"), ("Hoy Jarvis abre el navegador.", "abre el navegador"),
])
def test_answers_to_its_name(text, rest):
    assert voice.called(text) == (True, rest)


@pytest.mark.parametrize("text", ["Le dije a Jarvis que viniera mañana", "Vamos a servir la cena", "El jarabe está en la cocina", "Para servirle a usted", "Hola, Javier, ¿qué tal?", "Estuve en Jávea", "No, arriba no", "Harvey viene luego", "Ya vi la película", "Ya visteis el partido", "Hoy arriba no hay nadie", "Los carros están fuera", "Ya vais tarde"])
def test_does_not_answer_to_other_things(text):
    assert not voice.called(text)[0]


def test_orders_to_the_ear():
    for t in ("deja de escuchar", "Deja de escucharme, por favor", "apaga el micrófono", "no me escuches más"):
        assert voice.order(t) == "deaf", t
    for t in ("silencio", "cállate", "calla ya", "deja de hablar"):
        assert voice.order(t) == "silence", t
    for t in ("escúchame", "vamos a hablar", "modo conversación", "Escúchame bien"):
        assert voice.order(t) == "talk", t
    for t in ("escucha esta canción", "silencia el equipo", "deja de escuchar música en segundo plano", "¿has escuchado eso?", "calla que viene Marta"):
        assert voice.order(t) is None, t


def test_standby_forgets_what_is_not_for_him(api, monkeypatch):
    seen = []
    monkeypatch.setattr(voice.events, "emit", lambda k, d, **_: seen.append((k, d)))
    assert voice.react("mañana tengo que llamar al banco") is None and not seen
    assert voice.react("Jarvis, ¿qué hora es?") == "attention" and seen[-1] == ("voice.wake", {"mode": "attention", "text": "qué hora es?"})
    assert voice.react("Jarvis, escúchame") == "talk" and seen[-1][1]["mode"] == "talk"
    assert voice.react("Jarvis, silencio") == "silence" and seen[-1][0] == "voice.hush"


def test_deaf_is_real_and_lasts(api, monkeypatch):
    """Cierra el hilo que lee el micrófono y no lo vuelve a abrir al arrancar."""
    import threading
    closed = threading.Event()

    def listen():
        voice._stop.wait(5)
        closed.set()
    monkeypatch.setattr(voice, "status", lambda: {"wake": True})
    monkeypatch.setattr(voice, "_listen", listen)
    voice.start_wake()
    assert voice.db.get_setting("voice")["standby"] and not closed.is_set()
    voice.react("Jarvis, deja de escuchar")
    assert closed.wait(2) and voice.db.get_setting("voice")["standby"] is False
    voice._wake.join(2)
    voice.boot()
    assert not voice._wake.is_alive()
    voice.start_wake()          # solo a mano
    assert voice._wake.is_alive()
    voice.stop_wake()
    assert not voice._wake.is_alive() and voice.db.get_setting("voice")["standby"] is False


class Sock:
    def __init__(self):
        self.sent, self.closed = [], False

    async def send_json(self, m):
        self.sent.append(m)

    async def send_bytes(self, _): ...

    async def close(self):
        self.closed = True

    def of(self, kind):
        return [m for m in self.sent if m["type"] == kind]


class Head:
    """Un modelo de mentira: usa una herramienta, espera a que le den paso y contesta."""
    gates: dict = {}
    maker = SimpleNamespace(execution="cloud")

    def __init__(self):
        self.notes, self.busy = [], False

    async def think(self, task_id, text, hear, spoken=False, scope=None):
        self.busy = True
        try:
            if gate := self.gates.get(text):
                yield "tool", "Read"
                await gate.wait()
            yield "gesture", "ironia"
            yield "text", f"Hecho lo de {text}."
        finally:
            self.busy = False


@pytest.fixture
def talk(api, monkeypatch):
    from contextlib import asynccontextmanager
    main = Head()
    monkeypatch.setattr(voice, "speak", lambda t, steps=4: b"wav")
    monkeypatch.setattr(voice, "canned", lambda t: b"wav")
    monkeypatch.setattr(voice, "stop_wake", lambda keep=True: voice._want(False))
    monkeypatch.setitem(mind.minds, "x", main)

    @asynccontextmanager
    async def on(cid, busy_with=""):
        yield Head() if main.busy else main
    monkeypatch.setattr(mind, "on", on)
    Head.gates = {}

    def go(scene):
        async def play():
            from jarvis import orchestrator
            orchestrator.bind()
            t = live.Talk(Sock(), SimpleNamespace(id="d", name="PC"))
            t.ear = SimpleNamespace(on=False, text="")
            live.current = t
            mouth = asyncio.create_task(t._speaker())

            async def drain():
                """El altavoz del navegador: suena y avisa."""
                for _ in range(12):
                    await asyncio.sleep(0.02)
                    if t.playing:
                        while t.started < len(t.sent):
                            await t._control({"type": "started", "gen": t.gen})
                        await t._control({"type": "drained", "n": t.count})
            try:
                await scene(t, drain)
            finally:
                live.current = None
                mouth.cancel()
        asyncio.run(play())
    return go


def test_new_request_does_not_wait_for_the_old_one(talk):
    async def scene(t, drain):
        Head.gates["revisa el disco entero"] = gate = asyncio.Event()
        await t.heard("revisa el disco entero")
        await drain()
        first = t.turn
        await t.heard("cuéntame un chiste de informáticos")
        assert first.back and first.live and t.turn is not first
        await drain()
        assert any("chiste" in m["text"] for m in t.sock.of("say")) and first.live      # contestado con lo otro aún en marcha
        gate.set()
        await drain()
        await asyncio.sleep(0.4)
        await drain()
        assert any("Hecho lo de revisa el disco entero" in m["text"] for m in t.sock.of("say")) and not t.behind
        assert t.sock.of("say")[-1]["gesture"] == "exito"
    talk(scene)


def test_correction_replaces(talk):
    async def scene(t, drain):
        Head.gates["busca vuelos para el lunes"] = asyncio.Event()
        await t.heard("busca vuelos para el lunes")
        await drain()
        first = t.turn
        await t.heard("no, espera, mejor para el martes")
        assert not first.live and not t.behind
    talk(scene)


def test_silence_stops_the_voice_not_the_work(talk):
    async def scene(t, drain):
        Head.gates["haz el informe largo"] = gate = asyncio.Event()
        await t.heard("haz el informe largo")
        await drain()
        turn, gen = t.turn, t.gen
        await t.heard("Jarvis, silencio")
        assert t.gen > gen and t.sock.of("stop") and turn.live and t.state == "listening"
        said = len(t.sock.of("say"))
        gate.set()
        await drain()
        assert not turn.live and len(t.sock.of("say")) == said       # acaba, y queda escrito sin decirlo
        assert "Hecho lo de haz el informe largo" in turn.out[-1]
    talk(scene)


def test_deaf_closes_the_microphone_before_goodbye(talk):
    async def scene(t, drain):
        await t.heard("Jarvis, deja de escuchar")
        kinds = [m["type"] for m in t.sock.sent]
        assert t.deaf and t.sock.of("mic") == [{"type": "mic", "on": False}] and "say" not in kinds[:kinds.index("mic")]
        await t._audio(b"\0" * voice.CHUNK * 2)       # aunque llegara audio, no se escucha
        await drain()
        await asyncio.sleep(0.2)
        assert t.sock.closed and voice.db.get_setting("voice")["standby"] is False
    talk(scene)


def test_just_the_name_and_conversation_mode(talk):
    async def scene(t, drain):
        t.mode = "attention"
        await t.heard("Jarvis")
        await drain()
        assert t.sock.of("say")[-1]["text"] in voice.HELLO
        await t.heard("escúchame")
        assert t.mode == "talk" and t.sock.of("mode")[-1]["value"] == "talk"
    talk(scene)


def test_local_answers_need_no_model():
    from datetime import datetime

    from jarvis import router
    at = datetime(2026, 12, 24, 13, 5)
    assert router.match("¿Qué hora es?", at)["reply"] == "Es la 1 y 5 de la tarde."
    assert router.match("Jarvis, ¿qué día es hoy?", at)["reply"] == "Hoy es jueves, 24 de diciembre."
    assert router.match("¿Cómo van los trabajos?")["tool"] == "work.list"
    assert router.match("para todos los trabajos")["args"] == {"id": "todos", "action": "stop"}
    assert router.match("pausa los trabajos")["args"]["action"] == "pause"


def test_an_abbreviation_does_not_end_the_sentence():
    assert live.split("Roma nació en el 753 a. C. según la tradición. Luego creció", False)[0] == "Roma nació en el 753 a. C. según la tradición."
    assert live.split("Llama el Sr. Pérez. Dice que sí", False)[0] == "Llama el Sr. Pérez."
    assert live.split("Vale. Voy", False)[0] == "Vale." and live.split("Vamos a. C", False)[0] is None
