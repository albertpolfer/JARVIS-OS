"""Genera frontend/public/face.bin: la nube de puntos del rostro de JARVIS con sus gestos.

Parte de la malla y las expresiones de ICT-FaceKit (USC ICT, licencia MIT), la estiliza y la convierte en líneas de
escaneo, trazos de rasgos y ojos de luz. Solo hace falta para rehacer el rostro; JARVIS usa el archivo ya generado.

    python scripts/make_face.py CARPETA_CON_LOS_OBJ
"""
import json
import struct
import sys
from pathlib import Path

import numpy as np

SRC = Path(sys.argv[1])
OUT = Path(__file__).resolve().parents[1] / "frontend/public/face.bin"
rng = np.random.default_rng(7)
# Gestos del rostro, en el orden que usa frontend/src/face/rig.ts
MORPHS = {
    "jaw": {"jawOpen": 1}, "wide": {"mouthStretch_L": .8, "mouthStretch_R": .8}, "round": {"mouthPucker": .75, "mouthFunnel": .55},
    "smileL": {"mouthSmile_L": 1, "cheekSquint_L": .35}, "smileR": {"mouthSmile_R": 1, "cheekSquint_R": .35}, "frown": {"mouthFrown_L": 1, "mouthFrown_R": 1},
    "browL": {"browOuterUp_L": 1, "browInnerUp_L": .6}, "browR": {"browOuterUp_R": 1, "browInnerUp_R": .6}, "browDown": {"browDown_L": 1, "browDown_R": 1},
    "worry": {"browInnerUp_L": 1, "browInnerUp_R": 1}, "blinkL": {"eyeBlink_L": 1}, "blinkR": {"eyeBlink_R": 1}, "openEyes": {"eyeWide_L": 1, "eyeWide_R": 1},
    "squint": {"eyeSquint_L": 1, "eyeSquint_R": 1, "cheekSquint_L": .4, "cheekSquint_R": .4}, "press": {"mouthPress_L": 1, "mouthPress_R": 1},
    "teeth": {"mouthUpperUp_L": .8, "mouthUpperUp_R": .8, "mouthLowerDown_L": .8, "mouthLowerDown_R": .8},
}


def verts(name):
    return np.array([[float(x) for x in l.split()[1:4]] for l in (SRC / f"{name}.obj").open() if l.startswith("v ")])


def style(p):
    """De una cara media a la de JARVIS: mandíbula afinada, pómulos altos, cráneo más alto y cuello esbelto."""
    q = p.copy()
    x, y, z = p.T
    low = np.clip((1.5 - y) / 9, 0, 1)
    q[:, 0] = x * (0.965 - 0.13 * low ** 1.4 + 0.035 * np.exp(-((y - .6) / 1.7) ** 2))
    q[:, 1] = y + np.clip(y - 5.5, 0, None) * 0.10 - low * .35
    neck = np.clip((-8.5 - y) / 6, 0, 1)
    q[:, 0] *= 1 - .16 * neck
    q[:, 2] = z + 0.5 * np.exp(-((y + 7.2) / 1.6) ** 2 - (x / 2.4) ** 2)       # mentón definido
    return q


neutral = verts("neutral")
base = style(neutral)
need = sorted({k for m in MORPHS.values() for k in m})
shapes = {n: verts(n) - neutral for n in need}
delta = np.stack([style(neutral + sum(w * shapes[n] for n, w in m.items())) - base for m in MORPHS.values()])

faces, mat = [], ""
for line in (SRC / "neutral.obj").open():
    if line.startswith("usemtl"):
        mat = line.split()[1]
    elif line.startswith("f ") and mat in ("M_Face", "M_BackHead"):
        i = [int(s.split("/")[0]) - 1 for s in line.split()[1:]]
        faces += [(i[0], i[k], i[k + 1]) for k in range(1, len(i) - 1)]
faces = np.array(faces)
# La malla de la cabeza trae también las cuencas y el interior de la boca: fuera.
c = neutral[faces].mean(1)
socket = (np.abs(np.abs(c[:, 0]) - 3.1) < 1.75) & (np.abs(c[:, 1] - 3.6) < 1.7) & (faces.max(1) >= 11248)
faces = faces[~socket & ~((faces.min(1) >= 11248) & (faces.max(1) <= 13293))]
tri = base[faces]
nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
area = np.linalg.norm(nrm, axis=1) / 2
nrm /= np.maximum(area[:, None] * 2, 1e-9)
vn = np.zeros_like(base)
for k in range(3):
    np.add.at(vn, faces[:, k], nrm * area[:, None])
vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-9)

P, N, D, KIND = [], [], [], []      # posición, normal, gestos y clase: 0 líneas, 1 rasgos, 2 ojo izq., 3 ojo der., 4 polvo


def add(f, bary, kind):
    v = faces[f]
    P.append((base[v] * bary[:, :, None]).sum(1))
    n = (vn[v] * bary[:, :, None]).sum(1)
    N.append(n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9))
    D.append((delta[:, v] * bary[None, :, :, None]).sum(2).transpose(1, 0, 2))
    KIND.append(np.full(len(f), kind))


# 1) Líneas de escaneo: la cabeza cortada por planos, con puntos a paso constante. Curvadas: suben hacia los lados.
def height(p):
    return p[:, 1] - 0.010 * p[:, 0] ** 2 + 0.035 * (p[:, 2] - 8)


hv = height(base)
ht = hv[faces]
step = 0.0
y = -17.5
while y < 16.5:
    hit = np.where((ht.min(1) < y) & (ht.max(1) > y) & (nrm[:, 2] > -.35))[0]
    segs_f, segs_b = [], []
    for f in hit:
        pts = []
        for a, b in ((0, 1), (1, 2), (2, 0)):
            ha, hb = ht[f, a], ht[f, b]
            if (ha < y) != (hb < y):
                t, w = (y - ha) / (hb - ha), np.zeros(3)
                w[a], w[b] = 1 - t, t
                pts.append(w)
        if len(pts) == 2:
            length = np.linalg.norm((base[faces[f]] * (pts[1] - pts[0])[:, None]).sum(0))
            gap = 0.165 if -8.6 < y < 9 else 0.22
            n = length / gap
            n = int(n) + (rng.random() < n - int(n))
            for t in (np.arange(n) + rng.random()) / max(n, 1) % 1 if n else []:
                segs_f.append(f)
                segs_b.append(pts[0] * (1 - t) + pts[1] * t)
    if segs_f:
        add(np.array(segs_f), np.array(segs_b), 0)
    y += 0.205 if -5.6 < y < 6.6 else 0.29

# 2) Rasgos: labios, párpados, cejas y mandíbula, más densos y brillantes.
LM = [1225, 1888, 1052, 367, 1719, 1722, 2199, 1447, 966, 3661, 4390, 3927, 3924, 2608, 3272, 4088, 3443, 268, 493, 1914, 2044, 1401, 3615, 4240, 4114, 2734, 2509, 978, 4527, 4942, 4857, 1140, 2075, 1147, 4269,
      3360, 1507, 1542, 1537, 1528, 1518, 1511, 3742, 3751, 3756, 3721, 3725, 3732, 5708, 5695, 2081, 0, 4275, 6200, 6213, 6346, 6461, 5518, 5957, 5841, 5702, 5711, 5533, 6216, 6207, 6470, 5517, 5966]
from scipy.interpolate import CubicSpline  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

cen = cKDTree(tri.mean(1))
LINES = [(range(48, 60), True, 620, .055), (range(60, 68), True, 420, .035), (range(36, 42), True, 330, .035), (range(42, 48), True, 330, .035),
         (range(17, 22), False, 560, .20), (range(22, 27), False, 560, .20), (range(0, 17), False, 420, .05), (range(27, 31), False, 90, .05), (range(31, 36), False, 130, .06)]
for ids, closed, n, spread in LINES:
    k = base[[LM[i] for i in ids]]
    if closed:
        k = np.vstack([k, k[:1]])
    t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(k, axis=0), axis=1))]
    s = CubicSpline(t, k, bc_type="periodic" if closed else "natural")(rng.random(n) * t[-1])
    s = s + rng.normal(0, spread, s.shape) * [1, 1, .3]
    _, f = cen.query(s)
    a, b, cc = tri[f, 0], tri[f, 1], tri[f, 2]
    v0, v1, v2 = b - a, cc - a, s - a
    d00, d01, d11, d20, d21 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1), (v2 * v0).sum(1), (v2 * v1).sum(1)
    den = np.maximum(d00 * d11 - d01 * d01, 1e-9)
    v, w = np.clip((d11 * d20 - d01 * d21) / den, 0, 1), np.clip((d00 * d21 - d01 * d20) / den, 0, 1)
    k2 = np.maximum(v + w, 1)
    v, w = v / k2, w / k2
    add(f, np.stack([1 - v - w, v, w], 1), 1)

# 3) Polvo sobre la superficie: rompe la regularidad.
pr = area * (nrm[:, 2] > -.2)
f = rng.choice(len(faces), 1500, p=pr / pr.sum())
r1, r2 = np.sqrt(rng.random(1500)), rng.random(1500)
add(f, np.stack([1 - r1, r1 * (1 - r2), r1 * r2], 1), 4)

# 4) Ojos: anillos de luz sobre la esfera del ojo. Giran con la mirada en el sombreador.
EYES = []
for sgn, kind in ((1, 2), (-1, 3)):
    ec = style(np.array([[sgn * 3.095, 3.52, 7.98]]))[0]
    EYES.append(ec.tolist())
    R, pts = 1.62, []
    for rad, n, gapn in ((.60, 120, 0), (.52, 60, 6), (.40, 70, 0), (.30, 26, 3), (.17, 40, 0), (.09, 24, 0), (.03, 10, 0)):
        for i in range(n):
            a = i / n * 2 * np.pi
            if gapn and int(a / (2 * np.pi) * gapn * 2) % 2:
                continue
            pts.append((np.cos(a) * rad, np.sin(a) * rad))
    for a in np.linspace(0, 2 * np.pi, 40, endpoint=False):       # radios del iris
        for rad in np.linspace(.43, .50, 2):
            pts.append((np.cos(a) * rad, np.sin(a) * rad))
    pts = np.array(pts)
    z = np.sqrt(R ** 2 - (pts ** 2).sum(1))
    P.append(np.column_stack([pts, z]))         # relativos al centro del ojo
    N.append(np.column_stack([pts, z]) / R)
    D.append(np.zeros((len(pts), len(MORPHS), 3)))
    KIND.append(np.full(len(pts), kind))

P, N, D, KIND = map(np.concatenate, (P, N, D, KIND))
order = rng.permutation(len(P))                 # barajado: con los primeros n puntos ya hay una cara entera, para la versión pequeña
eye = KIND[order]
order = np.concatenate([order[(eye == 2) | (eye == 3)], order[(eye != 2) & (eye != 3)]])
P, N, D, KIND = P[order], N[order], D[order], KIND[order]
top = np.abs(D).max((0, 2))
head = json.dumps({"n": len(P), "eyes": EYES, "nEye": int(((KIND == 2) | (KIND == 3)).sum()), "morphs": list(MORPHS), "scale": 20 / 32767, "max": [round(float(x), 5) for x in top],
                   "source": "Derivado de ICT-FaceKit, (c) 2020 USC Institute for Creative Technologies, licencia MIT"}).encode()
head += b" " * (-(4 + len(head)) % 4)
with OUT.open("wb") as o:
    o.write(struct.pack("<I", len(head)) + head)
    o.write(np.round(P / 20 * 32767).astype("<i2").tobytes())
    o.write(b"\0" * (-(len(P) * 6) % 4))
    o.write(np.round(N * 127).clip(-127, 127).astype("i1").tobytes())
    o.write(KIND.astype("u1").tobytes())
    for k in range(len(MORPHS)):
        o.write(np.round(D[:, k] / max(top[k], 1e-9) * 127).astype("i1").tobytes())
print(len(P), {k: int((KIND == k).sum()) for k in range(5)}, OUT.stat().st_size)
