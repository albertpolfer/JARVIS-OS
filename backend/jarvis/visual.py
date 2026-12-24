"""Lo que JARVIS puede dibujar para explicarse. Aquí se define qué acepta la herramienta «mostrar» y se revisa lo que manda el modelo:
una gráfica sin datos, o un dibujo que intente ejecutar algo o salir a la red, no llega a la pantalla. La pinta frontend/src/Grafica.tsx."""
import math
import re

TYPES = ["table", "bars", "steps", "line", "area", "donut", "gauge", "number", "timeline", "flow", "compare", "scene"]
_S, _N = {"type": "string"}, {"type": "number"}


def _list(of):
    return {"type": "array", "items": of}


def _obj(**p):
    return {"type": "object", "properties": p}


TOOL = {"name": "mostrar", "description": (
    "Dibujar algo en pantalla mientras lo cuentas de palabra. Elige la forma por lo que quieras que se entienda: evolución en el tiempo, line o area (x + series); comparar cantidades, bars (items con value); "
    "reparto de un total, donut; un valor frente a su límite, gauge (value, min, max, unit); una o varias cifras clave, number; hechos con fecha, timeline (items con when); cómo se conectan las piezas de algo, flow (nodes + links); "
    "opciones enfrentadas, compare (items con pros y cons); instrucciones, steps; datos sueltos, table. Para explicar cómo funciona o se mueve algo (un motor, una órbita, un algoritmo, un gesto), scene: un SVG tuyo animado. "
    "En scene: viewBox «0 0 640 360», fondo transparente, trazos claros (#dff1ff, #5cc8ff, #9a8cff, #ffb957), textos de 16 o más, animado en bucle con <animate>, <animateTransform>, <animateMotion> o @keyframes; sin scripts, enlaces ni imágenes de fuera; menos de 6 KB. "
    "Solo datos reales o que hayas buscado; si son aproximados o inventados para ilustrar, dilo en note."),
    "inputSchema": {"type": "object", "required": ["type"], "properties": {
        "type": {"type": "string", "enum": TYPES}, "title": _S, "unit": _S, "note": _S, "value": _N, "min": _N, "max": _N, "columns": _list(_S), "rows": _list(_list(_S)), "x": _list(_S),
        "series": _list(_obj(name=_S, values=_list({"type": ["number", "null"]}))), "items": _list({**_obj(label=_S, value=_N, detail=_S, when=_S, pros=_list(_S), cons=_list(_S)), "required": ["label"]}),
        "nodes": _list({**_obj(id=_S, label=_S, detail=_S), "required": ["id", "label"]}), "links": _list({**_obj(label=_S, **{"from": _S, "to": _S}), "required": ["from", "to"]}), "svg": _S}}}

NEEDS = {"table": "rows", "bars": "items", "steps": "items", "donut": "items", "timeline": "items", "compare": "items", "line": "series", "area": "series", "flow": "nodes", "scene": "svg"}
# El marco de la escena ya está aislado (sin scripts ni red); esto es la segunda cerradura, y de paso le explica al modelo qué quitar.
_BAD = re.compile(r"<\s*(script|foreignobject|iframe|object|embed|link|meta|base|audio|video|a)\b|\son\w+\s*=|javascript:|@import|<!(doctype|entity)|(?:href|src)\s*=\s*[\"'](?!#|data:image/(?:png|jpeg|gif|webp))|url\(\s*[\"']?(?!#|[\"']?#)", re.I)


def _num(v):
    if isinstance(v, str):
        v = v.strip().replace(" ", "").replace("%", "").replace("€", "")
        v = v.replace(".", "").replace(",", ".") if "," in v else v
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _txt(v, n=300):
    return str(v)[:n] if v is not None else ""


def check(a):
    """Devuelve lo mismo ya limpio y con límites, o ValueError con lo que falta."""
    kind = a.get("type")
    if kind not in TYPES:
        raise ValueError(f"type tiene que ser uno de: {', '.join(TYPES)}.")
    need = NEEDS.get(kind)
    if need and not a.get(need):
        raise ValueError(f"a {kind} le falta «{need}».")
    v = {"type": kind, **{k: _txt(a[k], 200) for k in ("title", "unit", "note") if a.get(k)}, **{k: n for k in ("value", "min", "max") if (n := _num(a.get(k))) is not None}}
    if a.get("rows"):
        v["columns"] = [_txt(c, 80) for c in (a.get("columns") or [])][:12]
        v["rows"] = [[_txt(c) for c in (r if isinstance(r, list) else [r])][:12] for r in a["rows"][:200]]
    if a.get("items"):
        v["items"] = []
        for i in a["items"][:60]:
            i = i if isinstance(i, dict) else {"label": i}
            v["items"].append({"label": _txt(i.get("label"), 120), **{k: _txt(i[k]) for k in ("detail", "when") if i.get(k)}, **{k: [_txt(x, 160) for x in i[k]][:8] for k in ("pros", "cons") if isinstance(i.get(k), list)},
                               **({"value": n} if (n := _num(i.get("value"))) is not None else {})})
        if kind in ("bars", "donut") and not any("value" in i for i in v["items"]):
            raise ValueError("cada elemento necesita su «value» en número.")
    if a.get("series"):
        v["series"] = [{"name": _txt(s.get("name"), 60), "values": [_num(x) for x in (s.get("values") or [])][:400]} for s in a["series"][:6] if isinstance(s, dict)]
        v["x"] = [_txt(x, 30) for x in (a.get("x") or [])][:400]
        if not any(x is not None for s in v["series"] for x in s["values"]):
            raise ValueError("las series no traen valores.")
    if a.get("nodes"):
        v["nodes"] = [{"id": _txt(n.get("id"), 60), "label": _txt(n.get("label"), 60), **({"detail": _txt(n["detail"], 120)} if n.get("detail") else {})} for n in a["nodes"][:14] if isinstance(n, dict)]
        ids = {n["id"] for n in v["nodes"]}
        v["links"] = [{"from": _txt(e.get("from"), 60), "to": _txt(e.get("to"), 60), "label": _txt(e.get("label"), 40)} for e in (a.get("links") or [])[:30] if isinstance(e, dict) and e.get("from") in ids and e.get("to") in ids]
    if kind == "gauge" and "value" not in v or kind == "number" and "value" not in v and not v.get("items"):
        raise ValueError("falta «value».")
    if kind == "scene":
        svg = str(a["svg"]).strip()
        svg = svg[svg.find("<svg"):svg.rfind("</svg>") + 6] if "<svg" in svg and "</svg>" in svg else ""
        if not svg:
            raise ValueError("svg tiene que ser un <svg>…</svg> completo.")
        if len(svg) > 60_000:
            raise ValueError("el dibujo es demasiado grande.")
        if m := _BAD.search(svg):
            raise ValueError(f"quita «{m[0].strip()[:30]}»: en la escena no se admiten scripts, enlaces ni nada de fuera.")
        v["svg"] = svg
    return v
