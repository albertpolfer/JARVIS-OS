"""Manos y ojos de JARVIS en Windows: programas, ventanas, sonido, brillo y pantalla."""
import asyncio
import base64
import ctypes
import difflib
import io
import json
import os
import re
import subprocess
import threading
import time
from ctypes import wintypes
from pathlib import Path
from typing import Literal

import psutil
from pydantic import Field

from .. import gate, proc
from . import ALWAYS, SUPERVISED, Args, ToolError, here, tool

user = ctypes.WinDLL("user32", use_last_error=True) if os.name == "nt" else None      # en Linux solo corren las pruebas
_apps: dict[str, str] = {}
_apps_at = 0.0
_ui = threading.Lock()


def _norm(t):
    from ..router import norm
    return norm(t)


# --- Programas, carpetas y webs ---

def apps():
    """Todo lo que sale en el menú Inicio."""
    global _apps_at
    if not _apps or time.time() - _apps_at > 3600:
        o = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"],
                           capture_output=True, timeout=30, creationflags=proc.NO_WINDOW).stdout.decode("utf-8", "replace")
        _apps.clear()
        _apps.update({x["Name"]: x["AppID"] for x in json.loads(o or "[]") if not re.search(r"uninstall|desinstalar|readme|release notes|^https?:", x["Name"], re.I)})
        _apps_at = time.time()
    return _apps


ALIAS = {"word": "Word", "excel": "Excel", "powerpoint": "PowerPoint", "correo": "Outlook", "navegador": "Microsoft Edge", "edge": "Microsoft Edge", "chrome": "Google Chrome", "explorador": "Explorador de archivos", "terminal": "Terminal",
         "ajustes": "Configuración", "visual studio code": "Visual Studio Code", "vscode": "Visual Studio Code", "code": "Visual Studio Code", "teams": "Microsoft Teams", "notas": "Bloc de notas", "bloc de notas": "Bloc de notas"}


def find_app(name):
    all_, want = apps(), _norm(name).strip()
    by = {_norm(k): k for k in all_}
    for w in dict.fromkeys((want, _norm(ALIAS.get(want, "")))):
        if not w:
            continue
        if w in by:
            return by[w]
        near = sorted((k for k in by if re.search(rf"\b{re.escape(w)}", k)), key=len)
        if near:
            return by[near[0]]
    close = difflib.get_close_matches(want, by, 1, 0.72)
    return by[close[0]] if close else None


class Open(Args):
    target: str = Field(min_length=2, max_length=600, description="Nombre de un programa, ruta completa de un archivo o carpeta, o dirección web con https")


RUNS = re.compile(r"\.(exe|com|bat|cmd|ps1|psm1|vbs|vbe|js|jse|wsf|wsh|msi|msix|appx|scr|hta|lnk|reg|cpl|jar|py|pyw|url|dll|inf)$", re.I)


@tool("pc.open", "Abrir en el PC un programa, un archivo, una carpeta o una web", Open, describe=lambda a: f"Voy a abrir {a.target[:200]}")
def popen(a):
    t = a.target.strip().strip('"')
    if re.match(r"https?://", t, re.I):
        os.startfile(t)
        return {"text": "Abierto en el navegador."}
    p = Path(os.path.expandvars(t)).expanduser()
    if p.is_absolute():
        if not p.exists():
            raise ToolError("Esa ruta no existe.")
        if str(p).startswith("\\\\") or gate.SECRET.search(str(p)):
            raise ToolError("Esa ruta no la abro.")
        if p.is_file() and RUNS.search(p.name):
            raise ToolError("Es un programa o un script suelto. Abre los programas por su nombre del menú Inicio.")
        os.startfile(p)
        return {"text": f"Abierto: {p.name}."}
    name = find_app(t)
    if not name:
        raise ToolError(f"No encuentro «{t}» en el menú Inicio. Parecidos: {', '.join(difflib.get_close_matches(t, apps(), 5, 0.3)) or 'ninguno'}.")
    subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + apps()[name]], creationflags=proc.NO_WINDOW)
    return {"text": f"He abierto {name}."}


# --- Ventanas ---

def windows():
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        n = user.GetWindowTextLengthW(h)
        if not n or not user.IsWindowVisible(h) or user.GetWindowLongW(h, -20) & 0x80:     # ventanas de herramientas, fuera
            return True
        cloaked = ctypes.c_int()
        ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(h), 14, ctypes.byref(cloaked), 4)
        if cloaked.value:
            return True
        b = ctypes.create_unicode_buffer(n + 1)
        user.GetWindowTextW(h, b, n + 1)
        out.append({"id": h, "titulo": b.value, "programa": _process(h), "minimizada": bool(user.IsIconic(h))})
        return True
    user.EnumWindows(each, 0)
    return [w for w in out if w["titulo"] not in ("Program Manager", "JARVIS")]


def _process(h):
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId(wintypes.HWND(h), ctypes.byref(pid))
    try:
        return psutil.Process(pid.value).name()
    except psutil.Error:
        return ""


def find_window(name):
    ws, w = windows(), _norm(name)
    hit = next((x for x in ws if w in _norm(x["titulo"])), None) or next((x for x in ws if w.split()[0] in _norm(x["programa"])), None)
    if not hit and (app := find_app(name)):
        hit = next((x for x in ws if _norm(app).split()[-1] in _norm(x["titulo"])), None)
    if not hit:
        raise ToolError(f"No hay ninguna ventana de «{name}». Abiertas: {', '.join(x['titulo'][:40] for x in ws[:12]) or 'ninguna'}.")
    return hit


def front(h):
    if user.IsIconic(wintypes.HWND(h)):
        user.ShowWindow(wintypes.HWND(h), 9)
    user.keybd_event(0x12, 0, 0, 0)     # Windows solo cede el foco si parece que hay alguien al teclado
    user.SetForegroundWindow(wintypes.HWND(h))
    user.keybd_event(0x12, 0, 2, 0)
    time.sleep(0.25)


def foreground():
    """El programa que Albert tiene delante (solo el nombre y el título, para la ventana de JARVIS)."""
    if not user:
        return None
    h = user.GetForegroundWindow()
    if not h:
        return None
    b = ctypes.create_unicode_buffer(200)
    user.GetWindowTextW(wintypes.HWND(h), b, 200)
    p = _process(h)
    return None if CLOSED.match(p) or not p else {"app": re.sub(r"\.exe$", "", p, flags=re.I), "title": b.value[:120]}


@tool("pc.windows", "Ventanas abiertas en el PC", private=True)
def wins(a):
    return {"text": "\n".join(f"{w['titulo']} ({w['programa']}){' minimizada' if w['minimizada'] else ''}" for w in windows()) or "No hay ventanas abiertas."}


class Win(Args):
    window: str = Field(min_length=2, max_length=200, description="Parte del título o el programa")
    action: Literal["focus", "minimize", "maximize", "left", "right", "close"]


@tool("pc.window", "Traer al frente, minimizar, maximizar, poner a un lado o cerrar una ventana. Al cerrar, el programa pregunta si hay algo sin guardar", Win)
def win(a):
    w = find_window(a.window)
    h = wintypes.HWND(w["id"])
    if a.action == "close":
        user.PostMessageW(h, 0x10, 0, 0)
    elif a.action == "minimize":
        user.ShowWindow(h, 6)
    else:
        front(w["id"])
        if a.action == "maximize":
            user.ShowWindow(h, 3)
        elif a.action in ("left", "right"):
            user.ShowWindow(h, 9)
            r = wintypes.RECT()
            user.SystemParametersInfoW(48, 0, ctypes.byref(r), 0)
            half = (r.right - r.left) // 2
            user.MoveWindow(h, r.left + (half if a.action == "right" else 0), r.top, half, r.bottom - r.top, True)
    return {"text": f"{w['titulo'][:60]}: hecho."}


# --- Sonido y brillo ---

class Vol(Args):
    level: int | None = Field(None, ge=0, le=100)
    change: int | None = Field(None, ge=-100, le=100)
    mute: bool | None = None


@tool("pc.volume", "Ver o cambiar el volumen del PC", Vol)
def volume(a):
    import comtypes
    from pycaw.pycaw import AudioUtilities
    comtypes.CoInitialize()
    try:
        v = AudioUtilities.GetSpeakers().EndpointVolume
        if a.mute is not None:
            v.SetMute(a.mute, None)
        if a.level is not None or a.change is not None:
            new = a.level if a.level is not None else round(v.GetMasterVolumeLevelScalar() * 100) + a.change
            v.SetMasterVolumeLevelScalar(max(0, min(100, new)) / 100, None)
            if new > 0 and a.mute is None:
                v.SetMute(False, None)
        return {"text": f"Volumen al {round(v.GetMasterVolumeLevelScalar() * 100)} por ciento{', silenciado' if v.GetMute() else ''}."}
    finally:
        comtypes.CoUninitialize()


class Media(Args):
    action: Literal["play_pause", "next", "previous", "stop"]


@tool("pc.media", "Controlar la música o el vídeo que suena", Media)
def media(a):
    k = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2}[a.action]
    user.keybd_event(k, 0, 0, 0)
    user.keybd_event(k, 0, 2, 0)
    return {"text": "Hecho."}


class Bright(Args):
    level: int = Field(ge=5, le=100)


@tool("pc.brightness", "Cambiar el brillo de la pantalla del portátil", Bright)
def bright(a):
    r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", f"(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods) | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=[uint32]1;Brightness=[byte]{a.level}}}"],
                       capture_output=True, timeout=20, creationflags=proc.NO_WINDOW)
    if r.returncode or r.stderr.strip():
        raise ToolError("Esta pantalla no deja cambiar el brillo desde Windows.")
    return {"text": f"Brillo al {a.level} por ciento."}


# --- Ojos ---

KINDS = {"ButtonControl": "botón", "EditControl": "campo", "HyperlinkControl": "enlace", "ListItemControl": "elemento", "MenuItemControl": "menú", "TabItemControl": "pestaña", "CheckBoxControl": "casilla", "ComboBoxControl": "lista",
         "RadioButtonControl": "opción", "TreeItemControl": "elemento", "SplitButtonControl": "botón", "DataItemControl": "fila", "DocumentControl": "documento"}
CLOSED = re.compile(r"^(?:JARVIS|consent|CredentialUIBroker|LogonUI|SecHealthUI|SecurityHealth\w*|KeePass\w*|1Password|Bitwarden|keeper\w*|LastPass|mstsc|msrdc\w*)\.exe$", re.I)
TERMINAL = re.compile(r"^(?:WindowsTerminal|OpenConsole|powershell|pwsh|cmd|conhost|wt|mintty|bash|putty|regedit|mmc)\.exe$", re.I)
CHAT = re.compile(r"^(?:olk|outlook|ms-teams|teams|whatsapp\w*|slack|telegram|thunderbird|discord|hxoutlook)\.exe$", re.I)
RISK = re.compile(r"\b(?:enviar|send|publicar|post|publish|compartir|share|eliminar|delete|borrar|remove|quitar|vaciar|aceptar y|acepto|accept|agree|suscrib\w*|subscribe|instalar|install|permitir|allow|autorizar|authorize|confirmar|confirm"
                  r"|firmar|sign|responder|reply|guardar cambios|restablecer|reset|cerrar sesi[oó]n|sign out|log ?out)\b", re.I)
BUY = re.compile(r"\b(?:comprar|pagar|buy|pay|checkout|realizar pedido|place order|tramitar)\b", re.I)
MONEY = re.compile(r"\b(?:transferir|transferencia|transfer (?:money|funds)|bizum|invertir|trade|ingresar dinero|depositar)\b", re.I)
_seen: dict = {"items": [], "scale": 1.0, "origin": (0, 0), "hwnd": 0}


def _rect(h):
    r = wintypes.RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(h), 9, ctypes.byref(r), ctypes.sizeof(r))
    return r.left, r.top, r.right, r.bottom


def _elements(h, box, seconds=2.5):
    import uiautomation as ua
    out, end = [], time.time() + seconds
    with ua.UIAutomationInitializerInThread():
        stack = [(ua.ControlFromHandle(h), 0)]
        while stack and len(out) < 140 and time.time() < end:
            c, d = stack.pop()
            try:
                kind, name = KINDS.get(c.ControlTypeName), (c.Name or "").strip()
                if kind and (name or kind == "campo"):
                    r = c.BoundingRectangle
                    if r.width() > 3 and r.height() > 3 and r.left < box[2] and r.right > box[0] and r.top < box[3] and r.bottom > box[1] and not c.IsOffscreen:
                        out.append({"kind": kind, "name": name[:80], "x": (max(r.left, box[0]) + min(r.right, box[2])) // 2, "y": (max(r.top, box[1]) + min(r.bottom, box[3])) // 2})
                if d < 28:
                    stack += [(k, d + 1) for k in reversed(c.GetChildren())]
            except Exception:  # noqa: BLE001, S112 - un control que desaparece mientras se mira
                continue
    return sorted(out, key=lambda e: (e["y"] // 12, e["x"]))


class See(Args):
    window: str | None = Field(None, max_length=200, description="Ventana que mirar (se trae al frente). Vacío = la que está delante")


@tool("screen.see", "Ver una ventana del PC: imagen y lista numerada de lo que se puede pulsar", See, private=True)
def see(a):
    from PIL import ImageGrab
    with _ui:
        h = find_window(a.window)["id"] if a.window else user.GetForegroundWindow()
        if a.window:
            front(h)
        if not a.window and CLOSED.match(_process(h)):        # delante está la propia ventana flotante: se mira la siguiente
            h = next((w["id"] for w in windows() if not w["minimizada"] and not CLOSED.match(w["programa"])), h)
        if CLOSED.match(_process(h)):
            raise ToolError("Esa ventana es de seguridad o es la mía. No la miro.")
        box = _rect(h)
        sw, sh, ox, oy = user.GetSystemMetrics(78), user.GetSystemMetrics(79), user.GetSystemMetrics(76), user.GetSystemMetrics(77)
        box = (max(box[0], ox), max(box[1], oy), min(box[2], ox + sw), min(box[3], oy + sh))
        if box[2] - box[0] < 20 or box[3] - box[1] < 20:
            raise ToolError("Esa ventana no está a la vista.")
        img = ImageGrab.grab(box, all_screens=True)
        items = _elements(h, box)
        scale = min(1.0, 1280 / img.width, 900 / img.height)
        img = img.resize((round(img.width * scale), round(img.height * scale))).convert("RGB")
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=72)
        _seen.update(items=items, scale=scale, origin=box[:2], hwnd=h)
    if d := here.get():
        d.tainted = True        # lo que se lee en una pantalla no da órdenes
    title = next((w["titulo"] for w in windows() if w["id"] == h), "")
    return {"text": f"Ventana: {title} ({_process(h)}). Imagen de {img.width}x{img.height}.\n" + "\n".join(f"{i}. {e['kind']} «{e['name']}»" for i, e in enumerate(items, 1)), "image": base64.b64encode(buf.getvalue()).decode()}


# --- Manos ---

class Step(Args):
    do: Literal["click", "double", "right", "type", "key", "scroll", "wait"]
    n: int | None = Field(None, ge=1, description="Número de la lista de screen_see")
    x: int | None = Field(None, description="Punto de la imagen, si no está en la lista")
    y: int | None = None
    text: str | None = Field(None, max_length=4000, description="Texto que escribir, o tecla: enter, tab, esc, ctrl+s, alt+f4…")
    amount: int = Field(3, ge=-20, le=20, description="scroll: positivo baja; wait: segundos")


class Act(Args):
    steps: list[Step] = Field(min_length=1, max_length=8)


KEYS = {"enter": 13, "intro": 13, "tab": 9, "esc": 27, "escape": 27, "space": 32, "espacio": 32, "backspace": 8, "delete": 46, "supr": 46, "home": 36, "end": 35, "pageup": 33, "pagedown": 34, "left": 37, "up": 38, "right": 39, "down": 40,
        "ctrl": 17, "alt": 18, "shift": 16, "win": 91, **{f"f{i}": 111 + i for i in range(1, 13)}}


class _KI(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_void_p)]


class _MI(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("data", wintypes.DWORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_void_p)]


class _IN(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", _KI), ("mi", _MI)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _type(text):
    for ch in text:
        if ch == "\n":
            _press("enter")
            continue
        for unit in memoryview(ch.encode("utf-16-le")).cast("H"):
            ev = (_IN * 2)(_IN(1, ki=_KI(0, unit, 4, 0, None)), _IN(1, ki=_KI(0, unit, 6, 0, None)))
            user.SendInput(2, ev, ctypes.sizeof(_IN))
        time.sleep(0.004)


def _press(combo):
    codes = []
    for k in combo.lower().replace(" ", "").split("+"):
        c = KEYS.get(k) or (user.VkKeyScanW(ord(k)) & 0xFF if len(k) == 1 else 0)
        if not c:
            raise ToolError(f"No conozco la tecla {k}.")
        codes.append(c)
    for c in codes:
        user.keybd_event(c, 0, 0, 0)
    for c in reversed(codes):
        user.keybd_event(c, 0, 2, 0)


def _mouse(x, y, do):
    user.SetCursorPos(x, y)
    time.sleep(0.05)
    down, up = (8, 16) if do == "right" else (2, 4)
    for _ in range(2 if do == "double" else 1):
        user.mouse_event(down, 0, 0, 0, 0)
        user.mouse_event(up, 0, 0, 0, 0)
        time.sleep(0.06)


def _under(x=None, y=None):
    """Qué control hay en ese punto, o cuál tiene el foco: (nombre, programa, ventana, es contraseña)."""
    import uiautomation as ua
    with ua.UIAutomationInitializerInThread():
        try:
            c = ua.ControlFromPoint(x, y) if x is not None else ua.GetFocusedControl()
            names, k = [], c
            for _ in range(3):      # el texto puede estar en un padre del punto exacto
                if not k or k.ControlTypeName in ("WindowControl", "PaneControl", "DocumentControl"):
                    break
                names.append((k.Name or "")[:80])
                k = k.GetParentControl()
            top = c.GetTopLevelControl() if c else None
            return " ".join(dict.fromkeys(n for n in names if n)), psutil.Process(c.ProcessId).name() if c else "", (top.Name or "") if top else "", bool(getattr(c, "IsPassword", False)) if c else False
        except Exception:  # noqa: BLE001 - si no se sabe qué hay, se pregunta
            return "?", "", "", False


def danger(step, name, process, title, password):
    """(nivel, pregunta) si ese paso necesita un sí; lanza si no se hace nunca; None si es inocuo."""
    text = (step.text or "").lower().replace(" ", "")
    if CLOSED.match(process) or title.strip() == "JARVIS":
        raise ToolError("Esa ventana es de seguridad o es la mía. No la toco.")
    if password:
        raise ToolError("Es un campo de contraseña: eso lo escribe Albert.")
    where = title[:50] or process
    if step.do in ("type", "key"):
        if TERMINAL.match(process):
            raise ToolError("No escribo en una consola. Usa PowerShell directamente.")
        if step.do == "key" and re.search(r"win\+(?:r|x)$|ctrl\+alt|alt\+f4", text):
            raise ToolError("Esa combinación no la uso.")
        if re.match(r"code\.exe$", process, re.I):
            return SUPERVISED, f"Voy a escribir en {where}. ¿Lo hago?"
        enter = "enter" in text or "intro" in text if step.do == "key" else "\n" in (step.text or "")
        if (CHAT.match(process) or re.search(r"gmail|outlook|whatsapp|teams|messenger|linkedin", title, re.I)) and (enter or step.do == "key" and text == "alt+s"):
            return SUPERVISED, f"Voy a enviar lo que hay escrito en {where}. ¿Lo envío?"
        if step.do == "key" and text in ("delete", "supr", "shift+delete", "shift+supr") and re.match(r"explorer\.exe$", process, re.I):
            return SUPERVISED, "Voy a borrar lo que está seleccionado. ¿Lo hago?"
        return None
    if step.do in ("click", "double", "right"):
        if MONEY.search(name):
            raise ToolError("No muevo dinero. Eso lo hace Albert.")
        if BUY.search(name):
            return ALWAYS, f"Voy a pulsar «{name[:60]}» en {where}, que puede ser una compra. Confírmalo en la pantalla."
        if name == "?":
            return SUPERVISED, f"Voy a pulsar en un sitio de {where} que no sé identificar. ¿Lo hago?"
        if RISK.search(name):
            return SUPERVISED, f"Voy a pulsar «{name[:60]}» en {where}. ¿Lo hago?"
    return None


@tool("screen.act", "Usar el ratón y el teclado en la ventana que acabas de ver con screen_see. Hasta 8 pasos seguidos; después vuelve a mirar para comprobar", Act, private=True, describe=lambda a: "Voy a manejar el ratón y el teclado")
async def act(a):
    door = here.get()
    if not door:
        raise ToolError("Solo durante una conversación.")
    if not _seen["hwnd"] or not user.IsWindow(wintypes.HWND(_seen["hwnd"])):
        raise ToolError("Mira antes la ventana con screen_see.")
    if "manos" not in door.granted and gate.db.get_setting("autonomy") == "prudente":
        if not await door.ask("¿Me dejas manejar el ratón y el teclado durante esta conversación?", SUPERVISED, "screen.act", {"pasos": [s.model_dump(exclude_none=True) for s in a.steps]}):
            raise ToolError("Albert no quiere que maneje el ratón y el teclado.")
        door.granted.add("manos")
    done = []
    for s in a.steps:
        pt = None
        if s.do in ("click", "double", "right") or s.n or s.x is not None:
            if s.n:
                if s.n > len(_seen["items"]):
                    raise ToolError("Ese número no está en la lista.")
                pt = (_seen["items"][s.n - 1]["x"], _seen["items"][s.n - 1]["y"])
            elif s.x is not None and s.y is not None:
                pt = (round(_seen["origin"][0] + s.x / _seen["scale"]), round(_seen["origin"][1] + s.y / _seen["scale"]))
            else:
                raise ToolError("Falta decir dónde pulsar.")
        if s.do == "wait":
            await asyncio.sleep(min(max(s.amount, 0), 10))
            continue
        if await asyncio.to_thread(user.GetForegroundWindow) != _seen["hwnd"] and not done:
            await asyncio.to_thread(front, _seen["hwnd"])
        info = await asyncio.to_thread(_under, *(pt or ()))
        if s.n:
            info = (_seen["items"][s.n - 1]["name"] + " " + info[0].replace("?", ""), *info[1:])
        ask = danger(s, *info)
        if ask:
            if not await door.ask(ask[1], ask[0], "screen.act", {"donde": info[2], "control": info[0], "paso": s.model_dump(exclude_none=True)}):
                raise ToolError("Albert ha dicho que no a ese paso." + (f" Antes he hecho: {', '.join(done)}." if done else ""))
            await asyncio.to_thread(front, _seen["hwnd"])
            if (await asyncio.to_thread(_under, *(pt or ())))[1] != info[1]:
                raise ToolError("La pantalla ha cambiado mientras esperaba. Vuelve a mirarla.")
        if s.do in ("click", "double", "right"):
            await asyncio.to_thread(_mouse, *pt, s.do)
            done.append(f"{s.do} en «{info[0][:40]}»")
        elif s.do == "type":
            if pt:
                await asyncio.to_thread(_mouse, *pt, "click")
            await asyncio.to_thread(_type, s.text or "")
            done.append(f"escrito {len(s.text or '')} caracteres")
        elif s.do == "key":
            await asyncio.to_thread(_press, s.text or "")
            done.append(s.text or "")
        elif s.do == "scroll":
            if pt:
                user.SetCursorPos(*pt)
            user.mouse_event(0x800, 0, 0, ctypes.c_uint32(-120 * s.amount).value, 0)
            done.append("desplazado")
        await asyncio.sleep(0.25)
    return {"text": f"Hecho: {', '.join(done)}. Comprueba el resultado con screen_see."}
