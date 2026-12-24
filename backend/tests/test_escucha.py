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


def test_stop_listening_however_he_says_it():
    for t in ("para de escuchar", "para de escucharme", "quiero que dejes de escucharme", "puedes dejar de escuchar", "¿Puedes dejar de escucharme un rato?", "no quiero que me escuches", "desconéctate", "deja de escucharme ahora",
              "deja ya de escuchar", "Vale, gracias. Ya puedes dejar de escuchar.", "no me escuches", "ya no me escuches más", "no sigas escuchando", "apaga el micro", "apágame el micrófono", "cierra el micrófono, por favor", "quita el micro ya",
              "Jarvis deja de escucha", "deja escuchar", "apaga la escucha", "deja de oírme", "deja de grabarme", "corta el micrófono y descansa", "silencia tu micrófono", "duérmete", "deja de escucharme hasta que yo te diga",
              "te estoy diciendo que dejes de escucharme", "que dejes de escuchar", "quiero que apagues el micrófono", "deja de estar escuchando"):
        assert voice.order(voice.called(t)[1]) == "deaf", t
    for t in ("no dejes de escucharme", "¿has dejado de escucharme?", "¿cómo apago el micrófono?", "¿por qué no me escuchas?", "deja de escuchar a tu madre", "apaga el ordenador", "para la música", "¿me escuchas?", "apaga la luz del salón",
              "no quiero que dejes de escuchar", "cierra el navegador", "quita el volumen", "he dejado de escuchar podcasts", "escúchame"):
        assert voice.order(t) != "deaf", t


def test_his_own_echo_does_not_leave_the_voice_low(talk):
    async def scene(t, drain):
        sock = t.sock
        import numpy as np
        t.playing, t.sent = True, ["He revisado el ordenador y está todo en orden."]
        got = []
        t.ear = SimpleNamespace(on=True, talked=9, text="", feed=lambda x: got.pop(0) if got else [])
        raw = np.zeros(voice.CHUNK, np.int16).tobytes()
        got += [[("speech", "")], [("partial", "revisando el ordenado")], [("final", "he revisado el ordenador")]]
        for _ in range(3):
            await t._audio(raw)
        assert not sock.of("duck") and t.playing          # eco: ni baja ni se calla
        got += [[("partial", "oye")], [("final", "todo en orden")]]
        for _ in range(2):
            await t._audio(raw)
        assert [m["on"] for m in sock.of("duck")] == [True, False]
        t.ear = None
    talk(scene)


def test_the_model_can_close_the_ear(talk):
    from jarvis.tools import assist

    async def scene(t, drain):
        sock = t.sock
        t.loop, live.current = asyncio.get_running_loop(), t
        await asyncio.to_thread(assist.mic_off, assist.NoArgs())
        await asyncio.sleep(0.3)
        live.current = None
        assert t.deaf and sock.of("mic") == [{"type": "mic", "on": False}]
    talk(scene)
    assert router_hit("Deja de escucharme") == "mic.off"


def router_hit(t):
    from jarvis import router
    return router.match(t)["tool"]


def test_a_badly_heard_name_still_works_with_an_order():
    for t in ("Harvey, deja de escucharme", "Hardy, escúchame", "Harvey silencio", "Harvey, para descucharme", "Y Hardy, apaga el micrófono"):
        assert voice.called(t)[0], t
    for t in ("Harvey viene luego", "Hardy y Laurel eran dos", "Harry, ponte el abrigo", "Harvey escucha esta canción"):
        assert not voice.called(t)[0], t


def test_swallowed_syllables():
    for t in ("para descucharme", "deja descuchar", "quiero que dejes descucharme", "para de scucharme"):
        assert voice.order(t) == "deaf", t


def test_the_order_alone_is_enough_in_standby(api, monkeypatch):
    seen = []
    monkeypatch.setattr(voice.events, "emit", lambda k, d, **_: seen.append(k))
    assert voice.react("quiero que dejes de escucharme") == "deaf" and "voice.off" in seen
    voice._stop.clear()
    assert voice.react("deja de escuchar esa emisora") is None and voice.react("mi madre dice que deje de escucharme cuando hablo solo por la calle") is None


def test_the_wait_hears_a_faint_voice():
    import numpy as np
    rng, b = np.random.default_rng(0), voice.Boost()
    quiet = lambda a: (rng.normal(0, a, voice.CHUNK)).astype(np.int16)      # noqa: E731
    for _ in range(60):
        still = b(quiet(20))
    assert np.std(still) < 300          # el silencio no se convierte en ruido
    for _ in range(12):
        far = b(quiet(150))
    assert 900 < np.std(far) < 2600     # -47 dB sube a su sitio
    for _ in range(12):
        near = b(quiet(4000))
    assert np.std(near) < 4300


def test_what_is_not_for_him_leaves_no_trace(talk, monkeypatch):
    from jarvis import db

    class Tele(Head):
        async def think(self, *a, **k):
            yield "gesture", "nada"
            yield "text", "Esto no debería oírse."

    async def scene(t, drain):
        monkeypatch.setitem(mind.minds, "x", tele := Tele())
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def on(cid, busy_with=""):
            yield tele
        monkeypatch.setattr(mind, "on", on)
        await t.heard("y en los deportes el Barça ha empatado a dos en la prórroga")
        await drain()
        assert not t.sock.of("say") and t.state == "listening"
        with db.session() as s:
            assert not s.query(db.Message).filter(db.Message.text.contains("deportes")).count() and not s.query(db.Task).filter(db.Task.prompt.contains("deportes")).count()
    talk(scene)


def test_about_his_own_work(talk):
    async def scene(t, drain):
        from jarvis import crew  # noqa: F401
        Head.gates["revisa el disco entero"] = gate = asyncio.Event()
        await t.heard("¿Qué estás haciendo?")
        await drain()
        assert t.sock.of("say")[-1]["text"] in live.IDLE
        await t.heard("revisa el disco entero")
        await drain()
        turn = t.turn
        await t.heard("¿qué estás haciendo?")
        await drain()
        assert "revisa el disco entero" in " ".join(m["text"] for m in t.sock.of("say")[-3:]) and turn.live
        await t.heard("trabaja en segundo plano")
        await drain()
        assert turn.back and turn in t.behind and t.sock.of("say")[-1]["text"] in live.BACK or "?" in t.sock.of("say")[-1]["text"]
        await t.heard("cancela esa tarea")
        await drain()
        assert not turn.live and t.sock.of("say")[-1]["text"] in live.DROPPED
        gate.set()
    talk(scene)


def test_speak_louder_and_slower(talk):
    async def scene(t, drain):
        await t.heard("habla más alto")
        await t.heard("Jarvis, habla un poco más despacio")
        cfg = voice.db.get_setting("voice")
        assert cfg["volume"] == 1.25 and cfg["speed"] == .9
    talk(scene)


def test_clipped_order_while_he_talks(talk):
    async def scene(t, drain):
        t.playing, t.sent = True, ["Y entonces el servidor se quedó sin memoria."]
        await t.heard("escucharme")
        assert t.deaf
    talk(scene)


@pytest.mark.parametrize("t,what", [("Ya Arvis, escúchame", "talk"), ("Y a Arvis, escúchame", "talk"), ("Yardy, escúchame", "talk"), ("Y ardi, deja de escucharme", "deaf"), ("The Arvis, desconéctate", "deaf"), ("Que Arvis desconéctate", "deaf"), ("Y Arbis les conecta", "deaf")])
def test_name_as_the_pc_heard_it(t, what):
    """Transcripciones reales de la prueba en el PC con la voz muy baja."""
    yes, rest = voice.called(t)
    assert yes and voice.order(rest) == what


@pytest.mark.parametrize("t,yes", [("quiero que dejes de escuchar", True), ("deja de escuchar a tu madre", False), ("y ardía la casa", False), ("les conecta con el soporte", False)])
def test_without_the_name(t, yes):
    assert voice.alone(t) is yes and not voice.called(t)[0]


def test_later_sentences_are_prepared_whole_and_an_interruption_cuts_them(talk, monkeypatch):
    """La primera empieza ya; mientras suena, las demás se preparan enteras para salir a su volumen. Si Albert interrumpe, se deja de preparar."""
    import numpy as np
    asked, stops = [], []

    def stream(text, rate, stop=None, whole=False):
        asked.append((text, whole))
        stops.append(stop)
        if "eterna" in text:
            return None if stop.wait(3) else iter(())
        return iter([np.zeros(rate, np.float32)] * 4)
    monkeypatch.setattr(voice, "stream", stream)
    monkeypatch.setattr(voice, "speak", lambda t, steps=4: asked.append((t, "reserva")) or b"wav")

    async def scene(t, drain):
        t.rate = 24000
        t.say("Esta es la primera frase.")
        t.say("Segunda frase.")
        await asyncio.sleep(.2)
        assert asked == [("Esta es la primera frase.", False), ("Segunda frase.", True)]
        await t.hush()
        t.fresh()
        t.say("Una frase eterna.")
        await asyncio.sleep(.1)
        await t.hush()
        t.say("Ahora otra cosa distinta.")
        await asyncio.sleep(.2)
        assert stops[2].is_set() and asked[2:] == [("Una frase eterna.", False), ("Ahora otra cosa distinta.", False)]
    talk(scene)
