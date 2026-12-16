"""Dibuja los iconos de JARVIS (anillos y núcleo) para la PWA y la aplicación de Windows."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]


def icon(size, scale=1.0, rounded=False):
    n = size * 4
    im = Image.new("RGB", (n, n), "#04101f")
    glow = Image.new("RGB", (n, n), "#000000")
    g = ImageDraw.Draw(glow)
    c, r = n / 2, n / 2 * scale
    g.ellipse([c - r * .42] * 2 + [c + r * .42] * 2, fill="#1c7fa8")
    im = Image.blend(im, Image.composite(glow, im, glow.convert("L")).filter(ImageFilter.GaussianBlur(n * .05)), .75)
    d = ImageDraw.Draw(im)

    def arc(q, a, b, w, col):
        d.arc([c - r * q] * 2 + [c + r * q] * 2, a, b, fill=col, width=int(r * w))
    arc(.80, 135, 405, .06, "#17486b")
    arc(.80, 135, 330, .06, "#54d6ff")
    arc(.62, -30, 115, .05, "#bfeeff")
    arc(.62, 150, 295, .05, "#54d6ff")
    d.ellipse([c - r * .3] * 2 + [c + r * .3] * 2, outline="#e4f3ff", width=int(r * .055))
    d.ellipse([c - r * .13] * 2 + [c + r * .13] * 2, fill="#e4f3ff")
    im = im.resize((size, size), Image.LANCZOS)
    if rounded:
        m = Image.new("L", (n, n), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, n, n], n * .22, fill=255)
        im.putalpha(m.resize((size, size), Image.LANCZOS))
    return im


if __name__ == "__main__":
    pub, tauri = ROOT / "frontend/public/icons", ROOT / "desktop/src-tauri/icons"
    pub.mkdir(parents=True, exist_ok=True)
    tauri.mkdir(parents=True, exist_ok=True)
    icon(192, rounded=True).save(pub / "icon-192.png")
    icon(512, rounded=True).save(pub / "icon-512.png")
    icon(512, .78).save(pub / "maskable-512.png")
    icon(180, .9).save(pub / "apple-touch-icon.png")
    for s, n in ((32, "32x32.png"), (128, "128x128.png"), (256, "128x128@2x.png"), (512, "icon.png")):
        icon(s, rounded=True).save(tauri / n)
    icon(256, rounded=True).save(tauri / "icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (256, 256)])
