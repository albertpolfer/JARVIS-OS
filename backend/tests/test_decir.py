import numpy as np
import pytest

from jarvis import decir, sound


@pytest.mark.parametrize("a,b", [
    ("Son las 14:30", "Son las dos y media de la tarde"), ("a las 9:00", "a las nueve"), ("a las 21:45", "a las diez menos cuarto de la noche"), ("Tienes 21 reuniones", "Tienes veintiuna reuniones"), ("1 correo", "un correo"), ("21 días", "veintiún días"),
    ("200 personas", "doscientas personas"), ("1.234.567 euros", "un millón doscientos treinta y cuatro mil quinientos sesenta y siete euros"), ("un 3,5", "un tres coma cinco"), ("3.5 gigas", "tres coma cinco gigas"), ("el 24/12", "el veinticuatro de diciembre"),
    ("en 2026", "en dos mil veintiséis"), ("la CPU va al 12 por ciento", "la cepeú va al doce por ciento"), ("16 GB de RAM", "dieciséis gigas de RAM"), ("-5 grados", "menos cinco grados"), ("10-12 días", "diez a doce días"), ("0,05", "cero coma cero cinco"),
    ("llama al 932 114 508", "llama al nueve tres dos, uno uno cuatro, cinco cero ocho"), ("1.250,50 €", "mil doscientos cincuenta euros con cincuenta"), ("el disco C está lleno", "el disco cé está lleno"), ("612345678 archivos", "seiscientos doce millones trescientos cuarenta y cinco mil seiscientos setenta y ocho archivos"), ("el USB", "el uesebé"), ("vitamina C.", "vitamina C.")])
def test_spell(a, b):
    assert decir.spell(a) == b


def test_plainly():
    assert decir.plainly("A ver…") == "A ver."
    assert decir.plainly("Pues… abro Chrome y Teams") == "Pues, abro Croum y Tims."
    assert "…" not in decir.plainly("Hmm... no sé…, quizá") and ".." not in decir.plainly("Hmm... no sé…, quizá")


def tone(rate, sec, amp, f=180):
    return (amp * np.sin(2 * np.pi * f * np.arange(int(rate * sec)) / rate)).astype(np.float32)


def rms(x):
    return 20 * np.log10(np.sqrt(np.mean(x ** 2)))


def test_even_volume():
    """Dos frases, una floja y otra fuerte: se acercan. No se igualan del todo a propósito: corregir deprisa empeoraba la voz real (medido en el PC)."""
    out = [np.concatenate(list(sound.flow(np.array_split(tone(24000, 3, a), 37), "prueba", 24000, 48000))) for a in (.03, .05, .04)]
    assert all(abs(rms(x[len(x) // 2:]) + 19) < 3 for x in out) and max(abs(x).max() for x in out) <= 1


@pytest.mark.parametrize("to", [48000, 44100, 24000, 16000])
def test_resample_in_pieces(to):
    """A trozos suena igual que de una vez, y dura lo que tiene que durar."""
    x = tone(24000, 1, .3, 440)
    a, r = [], sound.Rate(24000, to)
    for c in np.array_split(x, 13):
        a.append(r(c))
    a = np.concatenate([*a, r(np.zeros(0, np.float32), True)])
    assert abs(len(a) - to) <= 3
    t = np.arange(len(a)) / to
    assert np.abs(a - .3 * np.sin(2 * np.pi * 440 * t))[200:-200].max() < .01


@pytest.mark.parametrize("speed", [.8, 1.25, 1.5])
def test_pace(speed):
    p, x = sound.Pace(speed, 24000), tone(24000, 2, .3)
    y = np.concatenate([*(p(c) for c in np.array_split(x, 20)), p(np.zeros(0, np.float32), True)])
    assert abs(len(y) / len(x) - 1 / speed) < .04 and np.abs(np.diff(y)).max() < .05      # sin saltos
