"""La voz: trozos que se pueden decir bien y sin fragmentos diminutos."""
from jarvis import live


def test_primer_trozo_no_es_un_fragmento_corto():
    # «Vale, Albert,» suena peor que una frase entera: no se corta en una coma tan pronto.
    said, rest = live.split("Vale, Albert, ahora mismo lo miro y te cuento qué pasa. Luego sigo", True)
    assert said is None or len(said) > 24


def test_primer_trozo_sale_en_la_coma_si_la_frase_es_larga():
    said, rest = live.split("Tienes tres reuniones hoy, la primera a las nueve y media. Luego sigo", True)
    assert said == "Tienes tres reuniones hoy," and rest.startswith(" la primera")


def test_voz_online_y_vuelta_a_la_local(monkeypatch):
    from jarvis import voice
    monkeypatch.setattr(voice.db, "get_setting", lambda k: {"voice": "edge-alvaro", "speed": 1.0})
    monkeypatch.setattr(voice, "_local", lambda text, name, speed, steps: b"local:" + name.encode())
    monkeypatch.setattr(voice, "_edge", lambda text, name, speed: b"online")
    assert voice.speak("Hola, Albert.") == b"online"

    def cae(*_):
        raise OSError("sin internet")
    monkeypatch.setattr(voice, "_edge", cae)
    assert voice.speak("Hola, Albert.") == b"local:" + voice.LOCAL.encode()


def test_voz_local_elegida_no_sale_a_internet(monkeypatch):
    from jarvis import voice
    monkeypatch.setattr(voice.db, "get_setting", lambda k: {"voice": "supertonic-6", "speed": 1.1})
    monkeypatch.setattr(voice, "_local", lambda text, name, speed, steps: name.encode())
    monkeypatch.setattr(voice, "_edge", lambda *a: (_ for _ in ()).throw(AssertionError("no debe salir a internet")))
    assert voice.speak("Hola") == b"supertonic-6"


def test_migra_una_sola_vez_de_la_voz_online_a_la_local(monkeypatch):
    from jarvis import voice
    store = {"voice": {"voice": "edge-alvaro", "speed": 1.0}}
    monkeypatch.setattr(voice.db, "get_setting", lambda k: store.get(k))
    monkeypatch.setattr(voice.db, "set_setting", lambda k, v: store.__setitem__(k, v))
    voice.migrate()
    assert store["voice"]["voice"] == voice.LOCAL and store["voice_local_v2"]
    store["voice"]["voice"] = "edge-elvira"      # si la elige otra vez a mano, ya no se toca
    voice.migrate()
    assert store["voice"]["voice"] == "edge-elvira"


class Trozo:
    def __init__(self, x):
        self.x = x

    detach = cpu = lambda self: self

    def numpy(self):
        return self.x


class Modelo:
    sample_rate = 24000
    falla = False

    def __init__(self):
        self.pedido, self.hechos = [], 0

    def get_state_for_audio_prompt(self, name):
        return name

    def generate_audio_stream(self, state, text, stop=None):
        import numpy as np
        self.pedido.append((state, text))
        for i in range(20):
            if stop.is_set():
                return
            if self.falla and i == 0:
                raise RuntimeError("sin memoria")
            self.hechos += 1
            yield Trozo((.05 * np.sin(np.arange(1920) / 6 + i)).astype(np.float32))


def natural(monkeypatch, tmp_path, **cfg):
    from jarvis import voice
    m = Modelo()
    monkeypatch.setattr(voice, "_m", {"pocket": m})
    monkeypatch.setattr(voice, "natural", lambda: True)
    monkeypatch.setattr(voice.db, "get_setting", lambda k: {"voice": "pocket-marius", "speed": 1.0, **cfg})
    return voice, m


def test_la_voz_natural_sale_a_trozos_y_bien_escrita(monkeypatch, tmp_path):
    import numpy as np
    voice, m = natural(monkeypatch, tmp_path)
    x = list(voice.stream("Son las 9:30… abro Teams", 48000))
    assert m.pedido == [("marius", "Son las nueve y media, abro Tims.")]
    assert len(x) > 10 and abs(sum(map(len, x)) - 20 * 1920 * 2) < 2500
    assert .06 < np.sqrt(np.mean(np.concatenate(x)[-20000:] ** 2)) < .16       # la voz llega floja y sale a su volumen
    assert voice.speak("Hola").startswith(b"RIFF")


def test_si_se_interrumpe_deja_de_generar(monkeypatch, tmp_path):
    import threading
    voice, m = natural(monkeypatch, tmp_path)
    stop = threading.Event()
    it = voice.stream("Una frase larga", 24000, stop)
    next(it)
    stop.set()
    assert len(list(it)) <= 2 and m.hechos < 6
    assert voice.stream("Otra", 24000)          # el modelo queda libre


def test_si_la_voz_natural_falla_habla_la_de_reserva(monkeypatch, tmp_path):
    voice, m = natural(monkeypatch, tmp_path)
    m.falla = True
    monkeypatch.setattr(voice, "_local", lambda text, name, speed, steps: b"local:" + name.encode())
    assert voice.speak("Hola") == b"local:pocket-marius" and voice.stream("Hola", 48000) is None
    m.falla = False
    assert voice.stream("Hola", 48000) is None      # no insiste a cada frase
    voice._m["rest"] = 0
    assert voice.stream("Hola", 48000)


def test_estrena_la_voz_natural_una_sola_vez(monkeypatch):
    from jarvis import voice
    store = {"voice": {"voice": "supertonic-8", "speed": 1.1}, "voice_local_v2": True}
    monkeypatch.setattr(voice.db, "get_setting", lambda k: store.get(k))
    monkeypatch.setattr(voice.db, "set_setting", lambda k, v: store.__setitem__(k, v))
    monkeypatch.setattr(voice, "natural", lambda: False)
    voice.migrate()
    assert store["voice"]["voice"] == "supertonic-8"      # sin instalarla no se toca nada
    monkeypatch.setattr(voice, "natural", lambda: True)
    voice.migrate()
    assert store["voice"] == {"voice": voice.BEST, "speed": 1.1}
    store["voice"] = {"voice": "supertonic-8", "speed": 1.1}
    voice.migrate()
    assert store["voice"]["voice"] == "supertonic-8"


def test_mira_por_delante_y_no_se_atasca():
    """La primera frase sale según se genera, pero sabiendo lo que viene: una floja se corrige. Ni pierde audio ni espera de más."""
    import time

    import numpy as np
    from jarvis import sound
    rng = np.random.default_rng(1)
    x = (rng.normal(0, 1, 72000) * 10 ** (-30 / 20)).astype(np.float32)
    sound._usual["v"] = -22.0

    def made():
        for i in range(0, len(x), 1920):
            time.sleep(.01)
            yield x[i:i + 1920]
    t0, first, out = time.monotonic(), None, []
    for y in sound.flow(made(), "v", 24000, 24000, early=True):
        first = first or time.monotonic() - t0
        out.append(y)
    y = np.concatenate(out)
    assert first < .2 and time.monotonic() - t0 < 1.5 and abs(len(y) - len(x)) < 600
    assert abs(20 * np.log10(np.sqrt((y[-24000:] ** 2).mean())) + 19) < 1

    def broken():
        yield x[:1920]
        raise RuntimeError("sin memoria")
    try:
        list(sound.flow(broken(), "v", 24000, 24000, early=True))
        raise AssertionError("tenía que avisar")
    except RuntimeError:
        pass


def test_la_voz_natural_no_se_corta_por_las_comas():
    """Cada trozo lleva su entonación: «señor» suelto, o media frase, suena a robot."""
    assert live.split("Funcionando a pleno rendimiento, señor, y sin novedades. ¿Y usted?", True, True)[0] == "Funcionando a pleno rendimiento, señor, y sin novedades."
    assert live.split("Que usted esté aquí hablando conmigo es, como mínimo, sospechoso", True, True)[0] is None
    assert live.split("Porque aquí se ve un señor con el portátil abierto un 24 de diciembre por la tarde, y eso suele delatar cierto drama", True, True)[0] is None       # aún está llegando
    long = "Porque cualquiera que a las cuatro de la tarde del veinticuatro de diciembre le pregunta a su asistente qué tal está, señor, o tiene la agenda completamente vacía o está huyendo de algo"
    said, rest = live.split(long, True, True)
    assert said.endswith("señor,") and rest.startswith(" o tiene la agenda")
