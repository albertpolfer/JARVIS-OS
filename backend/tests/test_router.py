from datetime import datetime

import pytest

from jarvis.router import match
from jarvis.tools import desktop

NOW = datetime(2026, 12, 16, 17, 0)     # miércoles


@pytest.mark.parametrize("text,title,when", [
    ("recuérdame mañana a las 9 llamar a Gerard", "Llamar a Gerard", {"run_at": "2026-12-17T09:00"}),
    ("Recuérdame en 20 minutos sacar la pizza", "Sacar la pizza", {"run_at": "2026-12-16T17:20"}),
    ("recuérdame de lunes a viernes a las 8 revisar el correo", "Revisar el correo", {"cron": "0 8 * * mon-fri"}),
    ("recuérdame cada viernes a las 14:30 imputar horas", "Imputar horas", {"cron": "30 14 * * fri"}),
    ("avísame el viernes a las 10 de la mañana de que hay reunión", "Hay reunión", {"run_at": "2026-12-18T10:00"}),
    ("recuérdame a las 9 de la noche ir al gimnasio", "Ir al gimnasio", {"run_at": "2026-12-16T21:00"}),
    ("recuérdame a las 9 desayunar", "Desayunar", {"run_at": "2026-12-17T09:00"}),
    ("recuérdame el 2/1 a las 10 cerrar el proyecto", "Cerrar el proyecto", {"run_at": "2027-01-02T10:00"}),
    ("recuérdame el 23 de diciembre entregar", "Entregar", {"run_at": "2026-12-23T09:00"}),
    ("recuérdame pasado mañana pagar", "Pagar", {"run_at": "2026-12-18T09:00"}),
])
def test_reminders(text, title, when):
    r = match(text, NOW)
    assert r["tool"] == "reminder.create" and r["args"] == {"title": title, **when}


@pytest.mark.parametrize("text,tool", [
    ("¿Qué puedes hacer?", "help.show"), ("jarvis, ¿qué te puedo pedir?", "help.show"),
    ("Jarvis, ¿cómo va el PC?", "system.status"), ("qué procesos consumen más CPU", "system.processes"), ("abre la calculadora", "pc.open"), ("pon el volumen al 40", "pc.volume"), ("sube el volumen", "pc.volume"), ("volumen al cincuenta", "pc.volume"), ("pausa la música", "pc.media"), ("deshaz lo último", "work.undo"), ("deseas lo último", "work.undo"), ("con el volumen al ochenta y seis", "pc.volume"),
    ("recuerda que mi talla es la M", "memory.save"), ("apunta una tarea: comprar café para mañana", "todo.create"),
    ("errores de Windows", "powershell.query"),
    ("qué contenedores hay", "docker.list"), ("¿cuánto es 12,5 * 4?", "calc"), ("mis tareas", "todo.list"),
])
def test_local(text, tool, monkeypatch):
    monkeypatch.setattr(desktop, "apps", lambda: {"Calculadora": "x"})
    assert match(text, NOW)["tool"] == tool


@pytest.mark.parametrize("text", ["ayuda a Gerard con el informe", "explícame qué es un RAG", "abre el registro de Windows y borra todo", "redacta un correo para Gerard", "compara dos planes de Azure", "abre Excel y sube el volumen", "¿qué sabes sobre Gerard?", "investiga precios de Copilot", "abre la ventana que te dije ayer"])
def test_unsure_goes_to_claude(text):
    assert match(text, NOW) is None


def test_missing_date_asks():
    assert "Cuándo" in match("recuérdame llamar", NOW)["reply"]


@pytest.mark.parametrize("text,value", [("¿Cuánto es 12 por 12?", 144), ("cuánto es 100 entre 8", 12.5), ("calcula 7 más 5 menos 2", 10), ("cuánto es el 21 por ciento de 300", 63)])
def test_spoken_sums(text, value):
    hit = match(text)
    assert hit["tool"] == "calc" and eval(hit["args"]["expression"]) == pytest.approx(value)
