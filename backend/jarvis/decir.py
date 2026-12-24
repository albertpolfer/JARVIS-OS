"""De lo escrito a lo que se dice: cifras, horas, siglas y nombres extranjeros, como los pronunciaría alguien de aquí."""
import re

_U = "cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete dieciocho diecinueve veinte veintiuno veintidós veintitrés veinticuatro veinticinco veintiséis veintisiete veintiocho veintinueve".split()
_D = ["", "", "", "treinta", "cuarenta", "cincuenta", "sesenta", "setenta", "ochenta", "noventa"]
_C = ["", "ciento", "doscientos", "trescientos", "cuatrocientos", "quinientos", "seiscientos", "setecientos", "ochocientos", "novecientos"]
_MES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()


def number(n):
    if n < 0:
        return "menos " + number(-n)
    if n < 30:
        return _U[n]
    if n < 100:
        return _D[n // 10] + (f" y {_U[n % 10]}" if n % 10 else "")
    if n == 100:
        return "cien"
    if n < 1000:
        return _C[n // 100] + (f" {number(n % 100)}" if n % 100 else "")
    if n < 1_000_000:
        k, r = divmod(n, 1000)
        return ("mil" if k == 1 else f"{_short(number(k))} mil") + (f" {number(r)}" if r else "")
    if n < 10 ** 12:
        k, r = divmod(n, 1_000_000)
        return ("un millón" if k == 1 else f"{_short(number(k))} millones") + (f" {number(r)}" if r else "")
    return " ".join(_U[int(c)] for c in str(n))


def _short(s):
    """«uno» delante de un nombre: un, veintiún, treinta y un."""
    return re.sub(r"veintiuno$", "veintiún", re.sub(r"\buno$", "un", s))


def _agree(words, nxt):
    """Concuerda con lo que se cuenta: «21 reuniones» es veintiuna; «200 personas», doscientas."""
    if not nxt:
        return words
    fem = bool(re.match(r"(?:\w*(?:ciones|siones|niones|dades|tudes|as|a)|veces|mujeres|noches|tardes|imágenes|redes|claves|partes)$", nxt, re.I)) and not re.match(r"(?:días?|problemas?|programas?|sistemas?|temas?|mapas?|gigas?|megas?|teras?|gramas?|a|para|la|las)$", nxt, re.I)
    if fem:
        return re.sub(r"cientos\b", "cientas", re.sub(r"quinientos\b", "quinientas", re.sub(r"uno$", "una", words)))
    return _short(words) if re.match(r"[a-záéíóúñ]{3,}", nxt, re.I) and nxt.lower() not in ("por", "con", "que", "los", "las", "del", "para", "son", "está", "coma") else words


def _time(m):
    h, q = int(m[1]), int(m[2])
    if h > 23 or q > 59:
        return m[0]
    part = {0: "", 15: " y cuarto", 30: " y media", 45: None}.get(q, f" y {number(q)}")
    if part is None:
        h, part = h + 1, " menos cuarto"
    return ("una" if h % 12 == 1 else number(h % 12 or 12)) + part + ("" if 6 <= int(m[1]) < 13 or "de la" in m.string[m.end():m.end() + 8] else " de la tarde" if 13 <= int(m[1]) < 21 else " de la noche" if int(m[1]) >= 21 or not int(m[1]) else " de la madrugada")


def _num(m):
    raw, nxt = m[1], re.match(r" ?([a-záéíóúñ]+)", m.string[m.end():], re.I)
    whole, _, dec = raw.partition(",")
    if not dec and re.fullmatch(r"\d{1,3}\.\d{1,2}", whole):       # 3.5 escrito a la inglesa
        whole, dec = whole.split(".")
    whole = whole.replace(".", "")
    if len(whole) > 1 and whole[0] == "0" or len(whole) > 12:
        return " ".join(_U[int(c)] for c in whole)
    out = number(int(whole))
    if dec:
        z = len(dec) - len(dec.lstrip("0"))
        return out + " coma " + "cero " * z + (number(int(dec)) if dec.strip("0") else "")
    return _agree(out, nxt and nxt[1])


_LET = dict(zip("ABCDEFGHIJKLMNÑOPQRSTUVWXYZ", "a be ce de e efe ge hache i jota ka ele eme ene eñe o pe cu erre ese te u uve uvedoble equis i-griega zeta".split(), strict=True))
_WORDS = {"RAM", "SONICWALL", "JARVIS", "ESADE", "IBEX", "NASA", "OTAN", "COVID", "PYME", "PIN", "VIP", "SIM", "IVA", "ISO", "BIOS", "AVE", "OK", "NO", "SI", "TV", "SÍ", "YA", "DNI"}
# Como se dicen aquí. Solo para la voz que lee el castellano al pie de la letra, y solo los que se entienden mejor así (medido con el reconocedor en el PC).
_ALIAS = {"jarvis": "Yárvis", "chrome": "Croum", "teams": "Tims", "outlook": "Áutluc", "spotify": "Espótifai", "github": "Guítjab", "powershell": "Páuer-shel", "sharepoint": "Sherpóint",
          "youtube": "Yutub", "google": "Gúguel", "microsoft": "Máicrosoft", "iphone": "áifon", "wifi": "güifi", "wi-fi": "güifi", "email": "imeil", "online": "onláin", "hardware": "járgüer", "facebook": "Féisbuc",
          "excel": "Éxel", "gmail": "yimeil", "python": "Páiton", "linux": "Línux", "steam": "Estím", "netflix": "Nétflix"}


def _say(letters):
    """Siglas de un tirón y con el acento al final, como se dicen: CPU, «cepeú»; USB, «uesebé». Letra a letra suenan a deletreo."""
    names = [_LET[c] for c in letters]
    last = re.sub(r"[aeiou](?=[^aeiou]*$)" if len(names[-1]) < 3 or letters[-1] in "UQ" else r"[aeiou]", lambda m: m[0].translate(str.maketrans("aeiou", "áéíóú")), names[-1], count=1)
    return "".join(names[:-1]) + last


def _money(m):
    whole, cents = m[1].replace(".", ""), m[2]
    word = {"€": ("euro", "euros"), "$": ("dólar", "dólares")}[m[3]]
    return f"{whole} {word[0] if whole == '1' else word[1]}" + (f" con {int(cents)}" if cents and int(cents) else "")


_UNIT = {"GB": "gigas", "MB": "megas", "TB": "teras", "KB": "kas", "GHz": "gigahercios", "MHz": "megahercios", "km": "kilómetros", "kg": "kilos", "cm": "centímetros", "mm": "milímetros", "ms": "milisegundos", "h": "horas", "min": "minutos"}


def _phone(m):
    """Un teléfono se dice cifra a cifra, de tres en tres. «1.612.345.678» no lo es."""
    d = re.sub(r"\D", "", m[1])
    if "." in m[1] and not re.fullmatch(r"\d{3}\.\d{2}\.\d{2}\.\d{2}", m[1]) or m[1].isdigit() and re.match(r" (?!es\b|y\b|o\b|para\b|a\b)[a-záéíóú]{3,}", m.string[m.end():]):
        return m[0]
    return ", ".join(" ".join(_U[int(c)] for c in d[i:i + 3]) for i in (0, 3, 6))


def spell(text):
    """Cifras, horas, fechas y siglas en palabras. Vale para cualquier voz."""
    text = re.sub(r"(?<![\w.,])(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))? ?([€$])", _money, text)
    text = re.sub(r"(?<![\w.,])(?:\+34 ?)?([6789]\d{2}[ .]?(?:\d{3}[ .]?\d{3}|\d{2}[ .]?\d{2}[ .]?\d{2}))(?![\w,]|\.\d)", _phone, text)
    text = re.sub(r"(?<=\d) ?(GB|MB|TB|KB|GHz|MHz|km|kg|cm|mm|ms|h|min)\b(?!/)", lambda m: " " + (_UNIT[m[1]].rstrip("s") if re.search(r"(?<![\d.,])1$", m.string[:m.start()]) else _UNIT[m[1]]), text)
    t = re.sub(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b", lambda m: f"{number(int(m[1])) if m[1] not in ('1', '01') else 'uno'} de {_MES[int(m[2]) - 1]}" + (f" de {number(int(m[3]))}" if m[3] else "") if 1 <= int(m[2]) <= 12 and 1 <= int(m[1]) <= 31 else m[0], text)
    t = re.sub(r"\b(\d{1,2}):(\d{2})(?::\d{2})?(?: ?h(?:oras)?\b)?", _time, t)
    t = re.sub(r"\b(la) 1\b(?![.,:]\d)", r"\1 una", t, flags=re.I)
    t = re.sub(r"(?<=\d)[-–](?=\d)", " a ", t)
    t = re.sub(r"(?<![\w.,])-(?=\d)", "menos ", t)
    t = re.sub(r"\b1[.ªº]?[ªº]\b", "primero", t)
    t = re.sub(r"(?<![\w])(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)(?![\d])", _num, t)
    return re.sub(r"\b[A-ZÑ]{2,5}\b", lambda m: m[0] if m[0] in _WORDS or len(m[0]) > 3 and re.search("[AEIOU]", m[0]) else _say(m[0]), re.sub(r"(?<=[a-záéíóúñ] )[B-DF-HJ-NP-TV-XZ]\b(?![.'’])", lambda m: _say(m[0]), t))


def plainly(text):
    """Para la voz que lee al pie de la letra: además, los nombres como suenan y sin puntos suspensivos, con los que inventa sílabas."""
    t = re.sub(r"\s*(?:…|\.{2,})\s*(?=[.,;:!?]|$)", ",", text)
    t = re.sub(r"\s*(?:…|\.{2,})\s*", ", ", t)
    t = re.sub(r"[\w-]+", lambda m: _ALIAS.get(m[0].lower(), m[0]), spell(t))
    t = re.sub(r"\s*[;:]\s+", ", ", re.sub(r"\s*[—–]\s*", ", ", t))
    t = re.sub(r"[()\[\]\"“”/\\]", " ", t)
    t = re.sub(r"\s+([,.!?])", r"\1", re.sub(r"\s+", " ", t)).strip(" ,")
    return t if re.search(r"[.!?]$", t) else t + "."
