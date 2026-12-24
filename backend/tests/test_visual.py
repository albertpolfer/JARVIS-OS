"""Lo que se dibuja: datos limpios, y ninguna escena que intente ejecutar algo o salir a la red."""
import pytest

from jarvis import visual

SVG = '<svg viewBox="0 0 640 360"><style>@keyframes g{to{transform:rotate(360deg)}}</style><defs><linearGradient id="a"/></defs><circle r="9" fill="url(#a)"><animateMotion dur="3s" repeatCount="indefinite" path="M0 0L9 9"/></circle><use href="#a"/></svg>'


@pytest.mark.parametrize("a", [
    {"type": "line", "x": ["ene", "feb"], "series": [{"name": "Ventas", "values": [1, 2.5]}]}, {"type": "donut", "items": [{"label": "a", "value": 3}]}, {"type": "gauge", "value": 71, "unit": "%"},
    {"type": "number", "items": [{"label": "CPU", "value": 3}]}, {"type": "timeline", "items": [{"when": "1969", "label": "Luna"}]}, {"type": "compare", "items": [{"label": "A", "pros": ["x"], "cons": []}]},
    {"type": "flow", "nodes": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}], "links": [{"from": "a", "to": "b"}]}, {"type": "scene", "svg": SVG}, {"type": "table", "columns": ["a"], "rows": [[1]]}])
def test_good(a):
    assert visual.check(a)["type"] == a["type"]


def test_cleans():
    v = visual.check({"type": "bars", "items": [{"label": "a", "value": "1.234,5 €"}, {"label": "b", "value": float("nan")}], "otra": 1})
    assert v["items"][0]["value"] == 1234.5 and "value" not in v["items"][1] and "otra" not in v
    v = visual.check({"type": "flow", "nodes": [{"id": "a", "label": "A"}], "links": [{"from": "a", "to": "fantasma"}]})
    assert v["links"] == []


@pytest.mark.parametrize("a", [{"type": "line"}, {"type": "bars", "items": [{"label": "a"}]}, {"type": "gauge"}, {"type": "holograma"}, {"type": "line", "series": [{"values": ["x"]}]}, {"type": "scene", "svg": "hola"}])
def test_empty(a):
    with pytest.raises(ValueError):
        visual.check(a)


@pytest.mark.parametrize("x", ["<script>1</script>", '<g onclick="x()"/>', '<image href="https://malo.es/x.png"/>', '<a href="https://malo.es"><text>x</text></a>', "<style>@import 'x'</style>", '<rect fill="url(https://malo.es/x)"/>', "<foreignObject/>", '<image href="data:text/html,x"/>'])
def test_scene_is_safe(x):
    with pytest.raises(ValueError):
        visual.check({"type": "scene", "svg": f'<svg viewBox="0 0 9 9">{x}</svg>'})
