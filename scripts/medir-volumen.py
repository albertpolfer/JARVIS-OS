"""Mide cuánto cambia de volumen la voz natural entre frases y dentro de cada una, y compara ajustes de sound.Level sobre el mismo audio.
Uso, desde backend: python ../scripts/medir-volumen.py [voz ...]   No abre el micrófono ni suena nada."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from jarvis import decir, sound, voice  # noqa: E402

TEXTS = ["Vale.", "Son las dos y treinta y cinco de la tarde.", "Tienes tres reuniones hoy y la primera es a las diez.", "Hecho, y sin romper nada.",
         "He terminado el informe que me pediste, está en la carpeta de siempre.", "¿Quieres que lo envíe ya o lo miras tú primero?", "El disco tiene doce gigas libres, convendría limpiar un poco antes del lunes.",
         "Ha fallado la copia de anoche, pero la he vuelto a lanzar.", "Un segundo.", "Eso no te lo recomiendo: es más caro, tarda más y encima no arregla el problema de fondo.",
         "La primera opción es buena; la segunda, mejor.", "Buenos días, Albert. Hoy lo tienes tranquilo hasta las doce."]


def db(x):
    return 10 * np.log10(np.maximum(x, 1e-9))


def frames(x, rate):
    n = rate // 25
    return (x[:len(x) // n * n].reshape(-1, n) ** 2).mean(1)


def loud(p):
    return float(db(p[p > p.max() * .01].mean()))


def dip(p):
    """Cuánto cae el medio segundo más flojo con voz respecto a la frase."""
    k = 12
    w = [p[i:i + k][p[i:i + k] > p.max() * .01] for i in range(0, len(p) - k + 1, 3)]
    w = [float(db(x.mean())) for x in w if len(x) >= 6]
    return loud(p) - min(w) if w else 0.0


def raw(name):
    model, state = voice._pocket(name)
    for t in TEXTS:
        yield [c.detach().cpu().numpy().reshape(-1).astype(np.float32) for c in model.generate_audio_stream(state, decir.plainly(voice.plain(t)))], model.sample_rate


def treat(takes, name, whole=False, **k):
    level = type("L", (sound.Level,), k)
    keep, sound.Level = sound.Level, level
    try:
        sound._usual.clear()
        return [np.concatenate(list(sound.flow(iter(c), name, r, r, whole=whole))) for c, r in takes]
    finally:
        sound.Level = keep


if __name__ == "__main__":
    out = {}
    for name in [f"pocket-{x}" for x in sys.argv[1:] or ("george", "javert", "charles", "marius")]:
        takes = [x for _ in range(2) for x in raw(name)]
        r = takes[0][1]
        print(f"\n{name}: rango entre frases / desviación / caída dentro de la frase (media y peor), en dB")

        def show(label, xs):
            f = [frames(x, r) for x in xs]
            v, d = np.array([loud(p) for p in f]), [dip(p) for p in f]
            print(f"  {label:28} {np.ptp(v):4.1f} / {v.std():.2f} / {np.mean(d):.1f} y {max(d):.1f}")
        show("sin tratar", [np.concatenate(c) for c, _ in takes])
        for trust in (2, 4, 1000):
            for speed in (8,):
                show(f"confianza {trust} s, {speed} dB/s", treat(takes, name, TRUST=trust, SPEED=speed))
        show("entera (desde la 2.ª frase)", treat(takes, name, whole=True))
        out[name] = [[int(round(float(x))) for x in db(frames(np.concatenate(c), r))] for c, _ in takes[:12]]
    print("\nTrazas de la primera pasada (dB cada 40 ms):")
    for k, v in out.items():
        print(k, json.dumps(v, separators=(",", ":")))
