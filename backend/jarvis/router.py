"""Intenciones que se resuelven en local, sin gastar uso de Claude. Si no hay certeza, no responde nada."""
import re
from datetime import datetime, timedelta

_FROM = "áàäéèëíìïóòöúùüñÁÀÄÉÈËÍÌÏÓÒÖÚÙÜÑ"
_TO = "aaaeeeiiiooouuunAAAEEEIIIOOOUUUN"
DAYS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
CRON = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
NUM = {"un": 1, "una": 1, "dos": 2, "tres": 3, "cinco": 5, "diez": 10, "quince": 15, "veinte": 20, "media": 30}


def norm(t):
    """Minúsculas sin acentos, con la misma longitud que el original."""
    return t.translate(str.maketrans(_FROM, _TO)).lower()


_UNITS = ["cero", "una", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez", "once", "doce", "trece", "catorce", "quince", "dieciseis",
          "diecisiete", "dieciocho", "diecinueve", "veinte", "veintiuna", "veintidos", "veintitres", "veinticuatro", "veinticinco"]
SPOKEN = {w: i for i, w in enumerate(_UNITS)} | {"un": 1, "treinta": 30, "cuarenta": 40, "cuarenta y cinco": 45, "cincuenta": 50}
TENS = {"veinte": 20, "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80, "noventa": 90, "cien": 100}
_W = "|".join(sorted(SPOKEN, key=len, reverse=True))


def digits(text):
    """La voz escribe las horas en letra: «a las diez y veinte» -> «a las 10:20»; «dentro de cuarenta minutos» -> «dentro de 40 minutos»."""
    def swap(pattern, make):
        nonlocal text
        while m := re.search(pattern, norm(text)):
            text = text[:m.start()] + make(m) + text[m.end():]
    num = lambda w: int(w) if w.isdigit() else SPOKEN[w]     # noqa: E731
    swap(rf"\ba las? ({_W})\b", lambda m: f"a las {num(m[1])}")
    swap(rf"\ba las (\d{{1,2}}) menos (cuarto|{_W})\b", lambda m: f"a las {(int(m[1]) - 1) % 24}:{60 - (15 if m[2] == 'cuarto' else num(m[2])):02d}")
    swap(rf"\ba las (\d{{1,2}}) y ({_W})\b", lambda m: f"a las {m[1]}:{num(m[2]):02d}")
    swap(rf"\b(dentro de|en) ({_W}) (minutos?|horas?|dias?|semanas?)\b", lambda m: f"{m[1]} {num(m[2])} {m[3]}")
    swap(rf"\b(dia|el) ({_W}) de ({'|'.join(MONTHS)})\b", lambda m: f"{m[1]} {num(m[2])} de {m[3]}")
    return text


def parse_when(text, now=None):
    """Devuelve (resto, {'run_at'|'cron'} | None). Entiende las fechas habladas habituales."""
    now = now or datetime.now()
    text = digits(text)
    n, cuts = norm(text), []

    def find(p):
        m = re.search(p, n)
        if m:
            cuts.append(m.span())
        return m

    if m := find(r"\b(?:dentro de|en) (\d+|un|una|dos|tres|cinco|diez|quince|veinte|media) (minutos?|horas?|hora|dias?|semanas?)\b"):
        k = int(m[1]) if m[1].isdigit() else NUM[m[1]]
        unit = m[2]
        if m[1] == "media":
            delta = timedelta(minutes=30)
        else:
            delta = {"m": timedelta(minutes=k), "h": timedelta(hours=k), "d": timedelta(days=k), "s": timedelta(weeks=k)}[unit[0]]
        return _rest(text, cuts), {"run_at": (now + delta).isoformat(timespec="minutes")}

    h = find(r"\ba las? (\d{1,2})(?:[:.h](\d\d))?(?: y (media|cuarto))?(?: ?(?:horas?|h))?(?: de la (manana|tarde|noche)| ?(am|pm))?\b")
    hour, minute = 9, 0
    if h:
        hour, minute = int(h[1]), int(h[2] or {"media": 30, "cuarto": 15}.get(h[3], 0))
        if (h[4] in ("tarde", "noche") or h[5] == "pm") and hour < 12:
            hour += 12
        if hour > 23 or minute > 59:
            return text, None
    if find(r"\b((?:de )?lunes a viernes|cada dia laborable|los laborables|entre semana)\b"):
        return _rest(text, cuts), {"cron": f"{minute} {hour} * * mon-fri"}
    if find(r"\b(cada dia|todos los dias|a diario|cada manana)\b"):
        return _rest(text, cuts), {"cron": f"{minute} {hour} * * *"}
    if m := find(r"\b(?:cada|todos los|los) (lunes|martes|miercoles|jueves|viernes|sabados?|domingos?)\b"):
        return _rest(text, cuts), {"cron": f"{minute} {hour} * * {CRON[DAYS.index(m[1] if m[1] in DAYS else m[1][:-1])]}"}

    day = None
    if find(r"\bpasado manana\b"):
        day = now + timedelta(days=2)
    elif find(r"(?<!la )(?<!cada )\bmanana\b"):
        day = now + timedelta(days=1)
    elif find(r"\bhoy\b"):
        day = now
    elif m := find(r"\b(?:el )?(?:proximo )?(lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b"):
        day = now + timedelta(days=(DAYS.index(m[1]) - now.weekday() - 1) % 7 + 1)
    elif m := find(r"\b(?:el )?(?:dia )?(\d{1,2}) de (" + "|".join(MONTHS) + r")(?: de (\d{4}))?\b") or find(r"\b(?:el )?(?:dia )?(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b"):
        mon = MONTHS.index(m[2]) + 1 if m[2] in MONTHS else int(m[2])
        try:
            day = datetime(int(m[3] or now.year), mon, int(m[1]))
            if not m[3] and day.date() < now.date():
                day = day.replace(year=now.year + 1)
        except ValueError:
            return text, None
    if not day and not h:
        return text, None
    at = (day or now).replace(hour=hour, minute=minute, second=0, microsecond=0)
    if not day and at <= now:
        at += timedelta(days=1)
    return _rest(text, cuts), {"run_at": at.isoformat(timespec="minutes")}


def _rest(text, cuts):
    out = list(text)
    for a, b in cuts:
        out[a:b] = " " * (b - a)
    return clean("".join(out))


def clean(t):
    t = re.sub(r"\s+", " ", t).strip(" ,.;:")
    t = re.sub(r"^(?:que tengo que|que|de que|de|a)\s+", "", t, flags=re.I)
    return (t[:1].upper() + t[1:]) if t else t


def match(text, now=None):
    """{'agent','tool','args'} | {'reply'} | None."""
    raw = re.sub(r"^\s*(?:oye |hey |ok |hola )?jarvis[,:. ]+", "", text, flags=re.I).strip()
    t = norm(raw).strip(" ¿?¡!.")
    body = raw.strip()

    def use(agent, tool, **args):
        return {"agent": agent, "tool": tool, "args": args}

    from . import voice
    if voice.order(raw) == "deaf":      # también escrito
        return use("core", "mic.off")

    if re.fullmatch(r"(hola|buenas|buenos dias|buenas tardes|buenas noches|hey|jarvis)( jarvis)?", t):
        h = (now or datetime.now()).hour
        return {"reply": ("Buenas noches" if h < 6 or h >= 21 else "Buenos días" if h < 14 else "Buenas tardes") + ", Albert. ¿Qué necesitas?"}

    if re.fullmatch(r"(?:me dices |dime |sabes )?(?:que|la) hora (?:es|tienes)?(?: ahora)?|que hora", t):
        n = now or datetime.now()
        return {"reply": f"{'Es la' if n.hour % 12 == 1 else 'Son las'} {n.hour % 12 or 12} {'en punto' if not n.minute else f'y {n.minute}'} de la {'madrugada' if n.hour < 6 else 'mañana' if n.hour < 12 else 'tarde' if n.hour < 21 else 'noche'}."}
    if re.fullmatch(r"(?:que dia es(?: hoy)?|a que (?:dia )?estamos(?: hoy)?|que fecha es(?: hoy)?)", t):
        n = now or datetime.now()
        return {"reply": f"Hoy es {['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo'][n.weekday()]}, {n.day} de {MONTHS[n.month - 1]}."}

    if re.fullmatch(r"(?:dime |ensename |a ver )?(?:y )?(?:que (?:cosas )?(?:puedes|sabes) hacer(?: por mi)?|que (?:te |le )?puedo (?:pedir(?:te)?|decir(?:te)?|hacer contigo)|que (?:ordenes|comandos)(?: de voz)? (?:hay|tienes|entiendes)|ayuda|como funcionas)", t):
        return use("core", "help.show")

    if m := re.match(r"(?:recuerdame|avisame|ponme un recordatorio|pon un recordatorio|recordatorio)\b[,:]?\s*(?:de |para )?", t):
        rest, when = parse_when(body[_offset(body, t) + m.end():], now)
        if not when:
            return {"reply": "¿Cuándo te lo recuerdo? Dime, por ejemplo, «mañana a las 9»."}
        return use("automation", "reminder.create", title=(rest or "Recordatorio")[:200], **when)

    if m := re.match(r"(?:recuerda que|guarda en (?:la |tu )?memoria(?: que)?|memoriza(?: que)?|ten en cuenta que)[,:]?\s+", t):
        b = body[_offset(body, t) + m.end():].strip()
        return use("core", "memory.save", title=b[:80], body=b)
    if m := re.match(r"(?:apunta|anota|anade|agrega|crea)(?:me)?\s+(?:una |la |como )?(?:nueva )?(?:tarea|pendiente)\b[,:]?\s*(?:de |para )?", t):
        rest, when = parse_when(body[_offset(body, t) + m.end():], now)
        if rest:
            return use("automation", "todo.create", title=rest[:200], **({"due": when["run_at"][:10]} if when and "run_at" in when else {}))
    if re.fullmatch(r"(?:que tengo pendiente|(?:dime |muestrame |ver )?mis (?:tareas|pendientes)|lista de tareas|que tareas tengo)(?: hoy)?", t):
        return use("automation", "todo.list")
    if re.fullmatch(r"(?:como van |muestrame |ver |lista )?(?:de )?(?:mis|los) proyectos", t):
        return use("developer", "project.list")

    spoken = t
    for word, sign in (("multiplicado por", "*"), ("dividido (?:entre|por)", "/"), ("por ciento de", "% *"), ("por", "*"), ("entre", "/"), ("mas", "+"), ("menos", "-")):
        spoken = re.sub(rf"(?<=\d) {word} (?=\d)", f" {sign} ", spoken)
    if m := re.fullmatch(r"(?:cuanto (?:es|son)|calcula|cuanto da)\s+(?:el )?([\d\s+\-*/().,x%^]+)", spoken):
        e = m[1].replace("x", "*").replace("^", "**").replace(",", ".")
        e = re.sub(r"([\d.]+)\s*%", r"(\1/100)", e)
        if re.search(r"\d", e):
            return use("core", "calc", expression=e.strip())

    if re.search(r"\b(contenedores|docker)\b", t) and re.match(r"(?:que|cuantos|lista|muestrame|estado|hay|ver|como)\b", t) and len(t) < 60:
        return use("system", "docker.list")
    if len(t) < 70 and re.search(r"\b(que|cuales|programas?|procesos?)\b.*\b(consum\w+|gast\w+|usan?|usando|ocupan?)\b.*\b(memoria|ram|cpu|procesador|recursos)\b", t) or re.fullmatch(r"(?:ver |muestrame )?(?:los )?procesos", t):
        return use("system", "system.processes", sort="cpu" if "cpu" in t or "procesador" in t else "memory")
    if re.fullmatch(r"(?:ver |muestrame |lista )?(?:los )?servicios(?: de windows)?", t):
        return use("system", "system.services")
    for p, q in ((r"errores (?:recientes|de windows|del sistema)", "errores_recientes"), (r"(?:estado del )?(?:antivirus|defender)", "defender"),
                 (r"(?:estado del )?(?:cortafuegos|firewall)", "firewall"), (r"(?:ultimas )?actualizaciones(?: de windows| instaladas)?", "actualizaciones"),
                 (r"(?:programas|aplicaciones) (?:de inicio|que arrancan.*)", "inicio"), (r"salud de (?:los )?discos?", "discos_salud")):
        if re.fullmatch(rf"(?:ver |muestrame |dime |hay |como esta )?(?:el |la |los |las )?{p}", t):
            return use("system", "powershell.query", query=q)
    if len(t) < 70 and re.search(r"\b(como (?:va|esta|anda) (?:el |mi |este )?(?:pc|ordenador?|equipo|sistema)|estado del (?:pc|ordenador?|equipo|sistema)|cuanta (?:ram|memoria)|cuanto (?:disco|espacio)|espacio (?:libre|en disco)|uso de (?:cpu|ram|la cpu|la ram))\b", t):
        return use("system", "system.status")

    if m := re.fullmatch(r"(?:abre|abreme|lanza|inicia|ponme) (?:el |la |los |las |un |una )?([\w .&+-]{2,40}?)(?: por favor)?", t):
        from .tools import desktop
        try:
            name = desktop.find_app(m[1])
        except Exception:  # noqa: BLE001 - sin la lista de programas, que lo intente Claude
            name = None
        if name:
            return use("system", "pc.open", target=name)
    if m := re.fullmatch(r"(?:(sube|baja|pon|deja|ponme|con|pone)(?:me|lo)? )?(?:el |la )?(?:volumen|sonido|musica)(?: (?:al|a|en))?(?: (\d{1,3}|maximo|minimo|[a-z]+(?: y [a-z]+)?))?(?: (?:por ciento|%))?(?: un poco)?", t):
        n = {"maximo": 100, "minimo": 5, "tope": 100}.get(m[2] or "", SPOKEN.get(m[2] or "", TENS.get(m[2] or "")))
        if m[2] and " y " in m[2]:
            a, b = m[2].split(" y ", 1)
            n = TENS[a] + SPOKEN[b] if a in TENS and b in SPOKEN else None
        n = int(m[2]) if m[2] and m[2].isdigit() else n
        if n is not None and n <= 100:
            return use("system", "pc.volume", level=n)
        if not m[2] and m[1] in ("sube", "baja"):
            return use("system", "pc.volume", change=15 if m[1] == "sube" else -15)
    if re.fullmatch(r"(?:silencia|silencio total|quita) (?:el )?(?:sonido|volumen|pc|ordenador)|silencia el equipo", t):
        return use("system", "pc.volume", mute=True)
    if re.fullmatch(r"(?:activa|devuelve|pon) el sonido(?: otra vez)?", t):
        return use("system", "pc.volume", mute=False)
    if m := re.fullmatch(r"(?:(pausa|para|reanuda|sigue con|continua)(?: con)? (?:la )?(?:musica|cancion|video)|(siguiente|pasa(?: de| la)?|salta)(?: la)? cancion|cancion (anterior))", t):
        return use("system", "pc.media", action="previous" if m[3] else "next" if m[2] else "play_pause")
    if m := re.fullmatch(r"(?:(?:como (?:van|va|vas|llevas)|que tal van|estado de|ver|muestrame)(?: con)? (?:los |tus |las |mis )?(?:trabajos|encargos|tareas en marcha|agentes)|(?:en )?que (?:estas haciendo|andas|tienes en marcha|tienes entre manos))(?: ahora)?", t):
        return use("core", "work.list")
    if m := re.fullmatch(r"(para|cancela|deten|pausa|pon en pausa|reanuda|sigue con|continua con) (?:todos los |todos tus |los |tus )(?:trabajos|encargos|agentes)", t):
        return use("core", "work.control", id="todos", action="stop" if m[1] in ("para", "cancela", "deten") else "pause" if "pausa" in m[1] else "resume")
    if re.fullmatch(r"(?:deshaz|deshace|deseas|desead|desear|revierte|deshacer)(?: eso| lo ultimo| el ultimo cambio| lo que has hecho)", t):
        return use("core", "work.undo")
    return None


def _offset(body, t):
    """`t` es `body` sin signos al principio; devuelve cuántos se quitaron."""
    return len(body) - len(body.lstrip(" ¿?¡!."))
