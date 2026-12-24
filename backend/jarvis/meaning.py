"""Búsqueda por significado, en este PC: «el coche» encuentra «el Seat de Albert».

Usa multilingual-e5-small (MIT) con onnxruntime, que ya está instalado para la voz. Lo descarga scripts/install-voice.ps1
en data/models/meaning. Si falta, `near` devuelve una lista vacía y la memoria sigue buscando por palabras.
"""
import threading

from sqlalchemy import select

from . import config, db

DIR = config.MODELS / "meaning"
NAME = "e5-small"
_m: dict = {}
_lock = threading.Lock()


def ready():
    return (DIR / "model.onnx").is_file() and (DIR / "tokenizer.json").is_file()


def _load():
    with _lock:
        if "net" not in _m:
            import onnxruntime as ort
            from tokenizers import Tokenizer
            o = ort.SessionOptions()
            o.intra_op_num_threads = 2
            tok = Tokenizer.from_file(str(DIR / "tokenizer.json"))
            tok.enable_truncation(256)
            tok.enable_padding()
            _m["tok"], _m["net"] = tok, ort.InferenceSession(str(DIR / "model.onnx"), o, providers=["CPUExecutionProvider"])
        return _m["tok"], _m["net"]


def vectors(texts, kind="passage"):
    import numpy as np
    tok, net = _load()
    e = tok.encode_batch([f"{kind}: {t}" for t in texts])
    ids, mask = np.array([x.ids for x in e], np.int64), np.array([x.attention_mask for x in e], np.int64)
    feed = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
    out = net.run(None, {i.name: feed[i.name] for i in net.get_inputs()})[0]
    v = (out * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
    return (v / np.linalg.norm(v, axis=1, keepdims=True)).astype(np.float32)


def refresh():
    """Calcula lo que falta o ha cambiado."""
    with db.session() as s:
        have = dict(s.execute(select(db.MemoryVector.memory_id, db.MemoryVector.stamp)).all())
        todo = [(m.id, f"{NAME}:{m.updated}", f"{m.title}. {m.body[:900]}") for m in s.scalars(select(db.Memory)) if have.get(m.id) != f"{NAME}:{m.updated}"]
    for i in range(0, len(todo), 16):
        part = todo[i:i + 16]
        vs = vectors([t for _, _, t in part])
        with db.session() as s:
            for (id_, stamp, _), v in zip(part, vs):
                s.merge(db.MemoryVector(memory_id=id_, stamp=stamp, vec=v.tobytes()))
    return len(todo)


def near(query, limit=20):
    """[(id, parecido)] de lo más cercano en significado. Vacío si el modelo no está instalado."""
    if not ready():
        return []
    import numpy as np
    try:
        refresh()
        with db.session() as s:
            rows = s.execute(select(db.MemoryVector.memory_id, db.MemoryVector.vec)).all()
        if not rows:
            return []
        sim = np.stack([np.frombuffer(v, np.float32) for _, v in rows]) @ vectors([query], "query")[0]
    except Exception:  # noqa: BLE001 - un modelo dañado no puede dejar a JARVIS sin memoria
        return []
    # e5 da notas altas a todo; cuenta lo que destaca sobre el resto.
    floor = max(0.80, float(sim.max()) - 0.05)
    best = sorted(((rows[i][0], float(sim[i])) for i in range(len(rows)) if sim[i] >= floor), key=lambda x: -x[1])
    return best[:limit]
