from types import SimpleNamespace as S

import pytest

from jarvis.tools import ALWAYS, SUPERVISED, ToolError, desktop


def step(do, text=""):
    return S(do=do, text=text)


@pytest.mark.parametrize("args", [
    (step("click"), "Aceptar", "consent.exe", "Control de cuentas", False),
    (step("click"), "Aceptar", "keeperpasswordmanager.exe", "Keeper", False),
    (step("click"), "Cerrar", "JARVIS.exe", "JARVIS", False),
    (step("type", "abc"), "Contraseña", "chrome.exe", "Entrar", True),
    (step("type", "dir\n"), "", "WindowsTerminal.exe", "Terminal", False),
    (step("key", "win+r"), "", "explorer.exe", "Escritorio", False),
    (step("key", "alt+f4"), "", "notepad.exe", "Notas", False),
    (step("click"), "Transferir dinero", "chrome.exe", "Banco", False),
])
def test_never(args):
    with pytest.raises(ToolError):
        desktop.danger(*args)


@pytest.mark.parametrize("args,level", [
    ((step("click"), "Comprar ahora", "chrome.exe", "Tienda", False), ALWAYS),
    ((step("click"), "?", "notepad.exe", "Notas", False), SUPERVISED),
    ((step("type", "hola\n"), "", "ms-teams.exe", "Chat", False), SUPERVISED),
    ((step("type", "hola"), "", "Code.exe", "main.py", False), SUPERVISED),
    ((step("key", "delete"), "", "explorer.exe", "Descargas", False), SUPERVISED),
    ((step("click"), "Eliminar", "explorer.exe", "Descargas", False), SUPERVISED),
])
def test_asks(args, level):
    assert desktop.danger(*args)[0] == level


@pytest.mark.parametrize("args", [
    (step("type", "hola"), "", "notepad.exe", "Notas", False),
    (step("click"), "Aceptar", "calc.exe", "Calculadora", False),
    (step("key", "ctrl+s"), "", "notepad.exe", "Notas", False),
])
def test_free(args):
    assert desktop.danger(*args) is None


def test_find_app(monkeypatch):
    monkeypatch.setattr(desktop, "apps", lambda: {"Calculadora": "x", "Microsoft Teams": "y", "Bloc de notas": "z", "Visual Studio Code": "v"})
    assert desktop.find_app("calculadora") == "Calculadora"
    assert desktop.find_app("teams") == "Microsoft Teams"
    assert desktop.find_app("bloc de notas") == "Bloc de notas"
    assert desktop.find_app("programa inexistente xyz") is None
