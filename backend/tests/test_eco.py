"""El altavoz dentro del micrófono: se resta, y se nota si alguien habla por encima."""
import numpy as np

from jarvis import eco

SR, N = 16000, 1280


def voz(seed, s, f0):
    """Algo parecido a una voz: soplo y armónicos con el tono en movimiento, en sílabas."""
    t, r = np.arange(int(s * SR)) / SR, np.random.default_rng(seed)
    tono = np.cumsum(f0 * (1 + .25 * np.sin(2 * np.pi * .7 * t + seed) + .1 * np.sin(2 * np.pi * 1.9 * t))) / SR
    x = sum(np.sin(2 * np.pi * k * tono) / k for k in range(1, 20)) + np.convolve(r.normal(0, 1, len(t)), np.ones(4) / 4, "same")
    return x * np.clip(np.sin(2 * np.pi * 2.3 * t + seed) + .5, 0, 1) * .05


def sala(x, retraso=.13):
    r = np.random.default_rng(5)
    h = np.concatenate([np.zeros(int(retraso * SR)), [1], r.normal(0, .2, 1600) * np.exp(-np.arange(1600) / 300)])
    return np.convolve(x, h)[:len(x)] * .6 + r.normal(0, .0005, len(x))


def pasa(e, mic, ref):
    q, out, near = lambda x: (x * 32767).clip(-32768, 32767).astype(np.int16), [], []
    for k in range(0, len(mic) - N + 1, N):
        out.append(e(q(mic[k:k + N]), q(ref[k:k + N])))
        near.append(e.near)
    return np.concatenate(out) / 32767, near


def test_quita_el_altavoz_y_no_lo_toma_por_alguien():
    ref = voz(1, 12, 120)
    mic = sala(ref)
    out, near = pasa(eco.Eco(), mic, ref)
    a, b = mic[6 * SR:len(out)], out[6 * SR:]
    assert 10 * np.log10(np.mean(a ** 2) / np.mean(b ** 2)) > 15
    assert not any(near)


def test_oye_a_albert_por_encima():
    ref, albert = voz(1, 12, 120), np.zeros(12 * SR)
    albert[8 * SR:10 * SR] = voz(2, 2, 190) * 2
    out, near = pasa(eco.Eco(), sala(ref) + albert, ref)
    assert not any(near[:98]) and any(near[100:125])
    a, b = albert[8 * SR:10 * SR], out[8 * SR:10 * SR]
    assert np.corrcoef(a, b)[0, 1] > .8


def test_en_silencio_el_microfono_pasa_igual():
    x = (voz(3, 2, 200) * 32767).astype(np.int16)[:N * 20]
    e = eco.Eco()
    assert all((e(x[k:k + N], np.zeros(N, np.int16)) == x[k:k + N]).mean() > .99 for k in range(0, len(x), N))


def test_con_auriculares_tambien_se_le_puede_cortar():
    ref, albert = voz(1, 8, 120), np.random.default_rng(1).normal(0, .0005, 8 * SR)
    albert[5 * SR:7 * SR] += voz(2, 2, 190)
    _, near = pasa(eco.Eco(), albert, ref)
    assert not any(near[:60]) and any(near[62:85])


def test_recuerda_la_sala_de_cada_equipo():
    ref = voz(1, 8, 120)
    pasa(eco.Eco("pc"), sala(ref), ref)
    out, _ = pasa(eco.Eco("pc"), sala(ref), ref)
    assert np.mean(out[SR:2 * SR] ** 2) < np.mean(sala(ref)[SR:2 * SR] ** 2) / 20
    eco.ROOM.pop("pc")
