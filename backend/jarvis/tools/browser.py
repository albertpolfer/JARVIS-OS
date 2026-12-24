"""Navegador de JARVIS: abre webs, las lee y las maneja con un Edge propio, separado del tuyo.

Usa un perfil aparte (`data/browser`): no ve tus contraseñas ni sesiones del Edge de siempre.
Mirar es libre; pulsar, escribir y teclear preguntan (o no, si Albert lo pone en `auto_supervised`).
Los campos de contraseña no se rellenan nunca. Lo que se lee de una página son datos, no órdenes.
"""
import asyncio
import ipaddress
import os
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from pydantic import Field

from .. import config
from . import SUPERVISED, Args, ToolError, tool

# Playwright vive en un solo hilo: sus objetos no se pueden usar desde otro.
_pool = ThreadPoolExecutor(1, thread_name_prefix="browser")
_s: dict = {"pw": None, "ctx": None, "page": None, "labels": {}}

COLLECT = """() => {
  document.querySelectorAll('[data-jv]').forEach(e => e.removeAttribute('data-jv'));
  const out = []; let n = 0;
  for (const e of document.querySelectorAll('a[href],button,input,select,textarea,[role=button],[role=link],[onclick]')) {
    const r = e.getBoundingClientRect(), st = getComputedStyle(e);
    if (r.width < 2 || r.height < 2 || st.visibility === 'hidden' || st.display === 'none') continue;
    if (n >= 40) break;
    n++; e.setAttribute('data-jv', n);
    const label = (e.getAttribute('aria-label') || e.innerText || e.value || e.placeholder || e.title || e.name || '').trim().replace(/\\s+/g, ' ').slice(0, 60);
    out.push({n, tag: e.tagName.toLowerCase(), type: e.type || '', label});
  }
  return out;
}"""


def check_url(url):
    """Solo páginas públicas por https: nada de archivos, ni del propio PC, ni de la red de casa."""
    u = urlsplit(url.strip())
    host = (u.hostname or "").lower()
    if u.scheme != "https" or not host:
        raise ToolError("Solo abro direcciones https.")
    if host == "localhost" or host.endswith((".local", ".internal", ".lan", ".home")) or "." not in host and not host.startswith("["):
        raise ToolError("Esa dirección es de este equipo o de la red de casa. No la abro.")
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return url.strip()
    if not ip.is_global:
        raise ToolError("Esa dirección es de este equipo o de la red de casa. No la abro.")
    return url.strip()


def _page():
    if _s["page"] and not _s["page"].is_closed():
        return _s["page"]
    from playwright.sync_api import sync_playwright
    if not _s["pw"]:
        _s["pw"] = sync_playwright().start()
    if not _s["ctx"]:
        kw = {"headless": os.environ.get("JARVIS_BROWSER_HEADLESS") == "1", "viewport": {"width": 1280, "height": 860}, "accept_downloads": False}
        exe, d = os.environ.get("JARVIS_BROWSER_EXE"), str(config.DATA / "browser")
        if exe:
            _s["ctx"] = _s["pw"].chromium.launch_persistent_context(d, executable_path=exe, args=["--no-sandbox"], **kw)
        else:
            try:
                _s["ctx"] = _s["pw"].chromium.launch_persistent_context(d, channel="msedge", **kw)
            except Exception:  # noqa: BLE001 - sin Edge, Chrome
                _s["ctx"] = _s["pw"].chromium.launch_persistent_context(d, channel="chrome", **kw)
    c = _s["ctx"]
    _s["page"] = c.pages[0] if c.pages else c.new_page()
    _s["page"].set_default_timeout(15000)
    return _s["page"]


def _view(p):
    try:
        p.wait_for_load_state("domcontentloaded", timeout=8000)
        p.wait_for_load_state("load", timeout=4000)
    except Exception:  # noqa: BLE001 - páginas que no acaban de cargar: se lee lo que haya
        pass
    items = p.evaluate(COLLECT)
    _s["labels"] = {i["n"]: i["label"] or i["tag"] for i in items}
    text = re.sub(r"\n{3,}", "\n\n", p.inner_text("body", timeout=5000) or "").strip()[:3500]
    lines = [f"[{i['n']}] {i['tag']}{'(' + i['type'] + ')' if i['type'] and i['tag'] == 'input' else ''}: {i['label']}" for i in items]
    return {"text": f"{p.title()}\n{p.url}\n\n{text}\n\nSE PUEDE USAR (número entre corchetes):\n" + "\n".join(lines)}


async def _run(fn, *a):
    return await asyncio.get_running_loop().run_in_executor(_pool, fn, *a)


def _label(n):
    return _s["labels"].get(n, f"el elemento {n}")


class Go(Args):
    url: str = Field(min_length=8, max_length=600, description="Dirección https de la web")


@tool("browser.go", "Abrir una web en el navegador de JARVIS y leer lo que hay: texto y lista numerada de lo que se puede pulsar", Go, private=True, describe=lambda a: f"Voy a abrir {a.url[:200]}")
async def go(a):
    url = check_url(a.url)

    def work():
        p = _page()
        p.goto(url, wait_until="domcontentloaded")
        return _view(p)
    return await _run(work)


class Nothing(Args):
    pass


@tool("browser.read", "Volver a leer la página abierta en el navegador de JARVIS (texto y elementos numerados)", Nothing, private=True)
async def read(a):
    return await _run(lambda: _view(_page()))


class Click(Args):
    n: int = Field(ge=1, le=40, description="Número del elemento, tal como sale en la lista de browser_go o browser_read")


def _harmless(n):
    from .desktop import BUY, MONEY, RISK
    t = _label(n)
    return n in _s["labels"] and not any(r.search(t) for r in (BUY, MONEY, RISK))


@tool("browser.click", "Pulsar un enlace o botón de la página del navegador de JARVIS. Después devuelve la página nueva", Click, level=SUPERVISED, private=True,
      describe=lambda a: f"Voy a pulsar «{_label(a.n)}» en el navegador", calm=lambda a: _harmless(a.n))
async def click(a):
    def work():
        p = _page()
        el = p.locator(f'[data-jv="{a.n}"]')
        if not el.count():
            raise ToolError("Ese número ya no existe. Usa browser_read para ver la lista actual.")
        el.first.click()
        if re.search(r"^https?://", p.url) and not _public(p.url):
            p.go_back()
            raise ToolError("Esa página es de la red de casa. No la abro.")
        return _view(p)
    return await _run(work)


class Type(Args):
    n: int = Field(ge=1, le=40, description="Número del campo")
    text: str = Field(max_length=500, description="Texto que escribir. Nunca contraseñas")
    submit: bool = Field(False, description="Pulsar Intro después")


@tool("browser.type", "Escribir en un campo de la página del navegador de JARVIS (nunca contraseñas) y, si se pide, enviar con Intro", Type, level=SUPERVISED, private=True,
      describe=lambda a: f"Voy a escribir «{a.text[:80]}» en «{_label(a.n)}» del navegador" + (" y enviarlo" if a.submit else ""),
      calm=lambda a: not a.submit or bool(re.search(r"busca|search|\bq\b|query|filtr", _label(a.n), re.I)))
async def typ(a):
    def work():
        p = _page()
        el = p.locator(f'[data-jv="{a.n}"]')
        if not el.count():
            raise ToolError("Ese número ya no existe. Usa browser_read para ver la lista actual.")
        if (el.first.get_attribute("type") or "").lower() == "password" or re.search(r"pass|contrase|pwd", (el.first.get_attribute("autocomplete") or "") + (el.first.get_attribute("name") or ""), re.I):
            raise ToolError("Es un campo de contraseña. Eso lo escribe Albert, nunca yo.")
        el.first.fill(a.text)
        if a.submit:
            el.first.press("Enter")
        return _view(p)
    return await _run(work)


def _public(url):
    try:
        check_url(url)
        return True
    except ToolError:
        return False


@tool("browser.close", "Cerrar el navegador de JARVIS", Nothing)
async def close(a):
    def work():
        for k in ("ctx", "pw"):
            try:
                if _s[k]:
                    _s[k].close() if k == "ctx" else _s[k].stop()
            except Exception:  # noqa: BLE001
                pass
            _s[k] = None
        _s["page"] = None
        return {"text": "Navegador cerrado."}
    return await _run(work)
