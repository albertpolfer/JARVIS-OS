"""El estado que JARVIS cuenta de sí mismo: si algo falla, se ve."""
import zipfile

import pytest

from jarvis import checks, config, db, decir, initiative, meaning, memory, scheduler, voice


def test_checks_answer(api):
    r = api.get("/api/checks").json()
    assert [c["name"] for c in r] == ["Cerebro", "Voz", "Oído", "Memoria", "MegaMind", "Copia de seguridad", "Avisos en el móvil"]
    assert all(c["state"] in ("ok", "half", "bad") and c["text"] for c in r)


def test_broken_meaning_is_told(monkeypatch):
    """Con tokenizers 1.0 el modelo no cargaba y la memoria buscaba solo por palabras sin decirlo."""
    def boom():
        raise AttributeError("no attribute enable_truncation")
    m = memory.save(title="Algo que recordar", body="x", kind="personal")
    monkeypatch.setattr(meaning, "ready", lambda: True)
    monkeypatch.setattr(meaning, "_load", boom)
    monkeypatch.setattr(meaning, "_m", {})
    state, text = checks._meaning()
    assert state == "bad" and "enable_truncation" in text
    memory.delete(m["id"])


def test_tokenizers_has_what_memory_needs():
    t = pytest.importorskip("tokenizers")
    assert hasattr(t.Tokenizer, "enable_truncation") and hasattr(t.Tokenizer, "enable_padding")


def test_fallback_voice_is_not_hidden(monkeypatch):
    monkeypatch.setattr(voice, "status", lambda: {"tts": True})
    monkeypatch.setattr(voice, "natural", lambda: False)
    old = db.get_setting("voice")
    db.set_setting("voice", {**old, "voice": voice.BEST})
    assert checks._voice()[0] == "half"
    db.set_setting("voice", old)


def test_daily_backup(monkeypatch):
    db.set_setting("told", {})
    for _ in range(2):
        scheduler._backup()
    z = sorted((config.DATA / "backups").glob("jarvis-*.zip"))
    assert len(z) == 1 and "jarvis.db" in zipfile.ZipFile(z[0]).namelist()
    assert checks._backup()[0] == "ok"
    assert not initiative.once("copia", 22)


@pytest.mark.parametrize("a,b", [("Es la 1 y 16 de la tarde.", "Es la una y dieciséis de la tarde."), ("Quedamos a la 1.", "Quedamos a la una."), ("la 1,5", "la uno coma cinco")])
def test_one_o_clock(a, b):
    assert decir.spell(a) == b
