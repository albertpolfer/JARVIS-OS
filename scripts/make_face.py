"""Genera frontend/public/face.bin: la cabeza de JARVIS (malla, sombras y gestos) y los puntos de luz que la recorren.

Parte de la malla y las expresiones de ICT-FaceKit (USC ICT, licencia MIT) y la estiliza. De ahí salen dos cosas: la malla
que se ilumina como cristal (piel, dientes y cejas pelo a pelo, con la oclusión ya calculada) y una nube de
puntos por encima. Solo hace falta para rehacer el rostro; JARVIS usa el archivo ya generado. Pide además `embreex`.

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
    y += 0.40 if -5.6 < y < 6.6 else 0.50

# 3) Polvo sobre la superficie: rompe la regularidad.
pr = area * (nrm[:, 2] > -.2)
f = rng.choice(len(faces), 1500, p=pr / pr.sum())
r1, r2 = np.sqrt(rng.random(1500)), rng.random(1500)
add(f, np.stack([1 - r1, r1 * (1 - r2), r1 * r2], 1), 4)

# 3) La malla. Trozos: 0 piel, 1 dientes, 2 pelos de las cejas. Los ojos los dibuja el navegador: son dos esferas.
LM = [1225, 1888, 1052, 367, 1719, 1722, 2199, 1447, 966, 3661, 4390, 3927, 3924, 2608, 3272, 4088, 3443, 268, 493, 1914, 2044, 1401, 3615, 4240, 4114, 2734, 2509, 978, 4527, 4942, 4857, 1140, 2075, 1147, 4269,
      3360, 1507, 1542, 1537, 1528, 1518, 1511, 3742, 3751, 3756, 3721, 3725, 3732, 5708, 5695, 2081, 0, 4275, 6200, 6213, 6346, 6461, 5518, 5957, 5841, 5702, 5711, 5533, 6216, 6207, 6470, 5517, 5966]
from scipy.interpolate import CubicSpline  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402



def near(curve, pts):
    return cKDTree(curve).query(pts)


def polys(*names):
    out, m = [], ""
    for line in (SRC / "neutral.obj").open():
        if line.startswith("usemtl"):
            m = line.split()[1]
        elif line.startswith("f ") and m in names:
            i = [int(q.split("/")[0]) - 1 for q in line.split()[1:]]
            out += [(i[0], i[k], i[k + 1]) for k in range(1, len(i) - 1)]
    return np.array(out)


def curve(ids, closed=False, n=400):
    k = base[[LM[i] for i in ids]]
    if closed:
        k = np.vstack([k, k[:1]])
    t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(k, axis=0), axis=1))]
    return CubicSpline(t, k, bc_type="periodic" if closed else "natural")(np.linspace(0, t[-1], n))


def normals(p, tr):
    e = np.cross(p[tr[:, 1]] - p[tr[:, 0]], p[tr[:, 2]] - p[tr[:, 0]])
    n = np.zeros_like(p)
    for k in range(3):
        np.add.at(n, tr[:, k], e)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)


skin, teeth = polys("M_Face", "M_BackHead"), polys("M_Teeth")
nskin = normals(base, skin)
# Oclusión: cuánto cielo ve cada punto. Es lo que da volumen a las cuencas, la nariz y los labios.
import trimesh  # noqa: E402
from trimesh.ray.ray_pyembree import RayMeshIntersector  # noqa: E402

ray, ao = RayMeshIntersector(trimesh.Trimesh(base, np.vstack([skin, teeth]), process=False)), np.ones(len(base))
used = np.unique(np.vstack([skin, teeth]))
an = nskin.copy()
an[np.unique(teeth)] = normals(base, teeth)[np.unique(teeth)]
hits, W = np.zeros(len(used)), 0
for i in range(160):
    z = (i + .5) / 160
    a = i * 2.39996
    d = np.array([np.sqrt(1 - z * z) * np.cos(a), np.sqrt(1 - z * z) * np.sin(a), z])
    n = an[used]
    t1 = np.cross(n, np.where(np.abs(n[:, :1]) > .9, [[0, 1, 0]], [[1, 0, 0]]))
    t1 /= np.linalg.norm(t1, axis=1, keepdims=True)
    w = t1 * d[0] + np.cross(n, t1) * d[1] + n * d[2]
    hits += z * ~ray.intersects_any(base[used] + n * .03, w)
    W += z
ao[used] = hits / W
lip = curve(range(48, 60), True)
from matplotlib.path import Path as Poly  # noqa: E402

inside = Poly(lip[:, :2]).contains_points(base[:, :2]) & (base[:, 2] > 8.6)
dl, _ = near(lip, base)
mask = np.where(inside, np.clip(dl / .22, 0, 1), 0)                              # labios
brows = [curve(range(17, 22)), curve(range(22, 27))]
db = np.minimum(near(brows[0], base)[0], near(brows[1], base)[0])
mask = np.where(db < .75, -np.clip(1 - db / .75, 0, 1), mask)                     # piel bajo las cejas, en negativo
lid = np.minimum(near(curve(range(36, 42), True), base)[0], near(curve(range(42, 48), True), base)[0])
mask = np.where((lid < .32) & (db > .75), 2 + np.clip(1 - lid / .32, 0, .99), mask)      # borde de los párpados, de 2 a 3

MP, MD, MA, MM, MI, part = [base], [delta], [ao], [mask], [skin, teeth], [len(skin), len(teeth)]
# Cejas: cada pelo es un triángulo fino que sale de la piel, hacia arriba junto a la nariz y tumbado hacia la sien.
fc = cKDTree(tri.mean(1))
hair, at = [], len(base)
for b in brows:
    order = b if abs(b[0, 0]) < abs(b[-1, 0]) else b[::-1]        # de dentro afuera
    side = np.sign(order[0, 0])
    t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(order, axis=0), axis=1))])
    t /= t[-1]
    for _ in range(420):
        u = rng.random() ** .85 * .97
        k = int(np.searchsorted(t, u).clip(1, len(t) - 1))
        along = order[k] - order[k - 1]
        along /= np.linalg.norm(along)
        wide = .34 * (1 - .62 * u) * min(1, .55 + u * 5)
        root = order[k] + np.array([0, 1, 0]) * (rng.random() - .55) * 2 * wide * .8
        up = np.array([side * .25, 1, 0]) * max(0, 1 - u * 2.1) + along * min(1, .25 + u * 2) + np.array([0, .30 * (root[1] < order[k][1]) - .12, 0])
        up /= np.linalg.norm(up)
        length = (.62 - .22 * u) * (.75 + .5 * rng.random())
        w = np.cross(up, [0, 0, 1]) * .030
        for q, lift in ((root - w, .03), (root + w, .03), (root + up * length, .10)):
            _, f = fc.query(q)
            v0, v1, v2 = tri[f]
            n = nrm[f]
            q = q - n * np.dot(q - v0, n) + n * lift
            A = np.linalg.lstsq(np.vstack([np.stack([v0, v1, v2], 1), [1, 1, 1]]), np.r_[q - n * lift, 1], rcond=None)[0]
            hair.append((q, (delta[:, faces[f]] * A[None, :, None]).sum(1), rng.random()))
MP.append(np.array([h[0] for h in hair]))
MD.append(np.stack([h[1] for h in hair], 1))
MA.append(np.ones(len(hair)))
MM.append(np.array([h[2] for h in hair]))
MI.append(np.arange(len(hair)).reshape(-1, 3) + at)
part.append(len(hair) // 3)
MP, MD, MA, MM, MI = np.vstack(MP), np.concatenate(MD, 1), np.concatenate(MA), np.concatenate(MM), np.vstack(MI)
keep = np.unique(MI)
new = np.full(len(MP), -1)
new[keep] = np.arange(len(keep))
MP, MD, MA, MM, MI = MP[keep], MD[:, keep], MA[keep], MM[keep], new[MI]
EYES = [style(np.array([[g * 3.1359, 3.6073, 8.0181]]))[0].tolist() for g in (1, -1)]

P, N, D, KIND = map(np.concatenate, (P, N, D, KIND))
order = rng.permutation(len(P))                 # barajado: con los primeros n puntos ya hay una cara entera, para la versión pequeña
P, N, D, KIND = P[order], N[order], D[order], KIND[order]
top = np.abs(D).max((0, 2))
mtop = np.abs(MD).max((1, 2))
near0 = [np.where(np.abs(MD[k]).max(1) > max(mtop[k] * .002, 1e-4))[0] for k in range(len(MORPHS))]
head = json.dumps({"n": len(P), "eyes": EYES, "eyeR": 1.4979, "morphs": list(MORPHS), "scale": 20 / 32767, "max": [round(float(x), 5) for x in top],
                   "verts": len(MP), "parts": part, "mmax": [round(float(x), 5) for x in mtop], "hits": [len(x) for x in near0],
                   "source": "Derivado de ICT-FaceKit, (c) 2020 USC Institute for Creative Technologies, licencia MIT"}).encode()
head += b" " * (-(4 + len(head)) % 4)


def pad(b):
    return b + b"\0" * (-len(b) % 4)


with OUT.open("wb") as o:
    o.write(struct.pack("<I", len(head)) + head)
    o.write(pad(np.round(P / 20 * 32767).astype("<i2").tobytes()))
    o.write(pad(np.round(N * 127).clip(-127, 127).astype("i1").tobytes()))
    o.write(pad(KIND.astype("u1").tobytes()))
    for k in range(len(MORPHS)):
        o.write(pad(np.round(D[:, k] / max(top[k], 1e-9) * 127).astype("i1").tobytes()))
    o.write(pad(np.round(MP / 20 * 32767).astype("<i2").tobytes()))
    o.write(pad(np.round(MA * 255).clip(0, 255).astype("u1").tobytes()))
    o.write(pad(np.round((MM + 1) * 60).clip(0, 255).astype("u1").tobytes()))
    o.write(pad(MI.astype("<u2").tobytes()))
    for k, h in enumerate(near0):
        o.write(pad(h.astype("<u2").tobytes()))
        o.write(pad(np.round(MD[k, h] / max(mtop[k], 1e-9) * 32767).astype("<i2").tobytes()))
print(len(P), len(MP), part, OUT.stat().st_size)
