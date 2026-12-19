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
