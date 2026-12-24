from datetime import datetime

import pytest

from jarvis import live
from jarvis.router import norm, parse_when

NOW = datetime(2026, 12, 16, 17, 0)


@pytest.mark.parametrize("text,at,rest", [
    ("mañana a las diez llamar a Marta", "2026-12-17T10:00", "Llamar a Marta"),
    ("mañana a las nueve y media ir al banco", "2026-12-17T09:30", "Ir al banco"),
    ("hoy a las ocho menos cuarto de la tarde cenar", "2026-12-16T19:45", "Cenar"),
    ("dentro de cuarenta minutos sacar la pizza", "2026-12-16T17:40", "Sacar la pizza"),
    ("el viernes a las doce y veinte reunión", "2026-12-18T12:20", "Reunión"),
    ("el día tres de enero a la una comer", "2027-01-03T01:00", "Comer"),
])
def test_spoken_hours(text, at, rest):
    got, when = parse_when(text, NOW)
    assert when == {"run_at": at} and got == rest


def test_yes_no_and_friends():
    for t in ("sí", "sí, adelante", "vale", "claro que sí".replace("que ", ""), "venga, hazlo", "Sigue adelante"):
        assert live.YES.match(norm(t)), t
    for t in ("sí pero cambia el nombre", "vale la pena mirarlo", "no", "espera", "claro que no"):
        assert not live.YES.match(norm(t)), t
    assert live.NO.match("no, dejalo") and live.HUSH.match("vale, para") and not live.HUSH.match("para que sirve esto")
    assert live.BYE.match("nada mas, gracias. hasta luego") and not live.BYE.match("nada mas llegar a casa que hago")


def test_echo_is_not_albert():
    said = "Mañana se espera lluvia en Barcelona desde las once."
    assert live.echo("lluvia en Barcelona", said) and not live.echo("espera, mejor otra cosa", said)


def _oye(said, *turns):
    """Lo que JARVIS se toma como dicho por Albert. Cada turno: (evento, texto, si está hablando en ese momento)."""
    import asyncio
    from concurrent.futures import ThreadPoolExecutor
    import numpy as np
    got, cut = [], []
    k = object.__new__(live.Talk)
    k.sent, k.ducked, k.deaf, k.over, k.approval, k.playing, k.touched = [said], False, False, False, None, False, 0

    async def nada(*a, **b): return True

    async def heard(t): got.append(t)

    async def hush(): cut.append(1)
    k.send, k._his, k.heard, k.hush, k.pool = nada, nada, heard, hush, ThreadPoolExecutor(1)

    async def go():
        for kind, text, k.playing in turns:
            k.ear = type("Ear", (), {"feed": lambda s, x: [(kind, text)], "buf": [], "clip": []})()
            await k._audio(np.zeros(live.voice.CHUNK, np.int16).tobytes())
    asyncio.run(go())
    k.pool.shutdown()
    return got, len(cut)


def test_su_propio_eco_no_cuenta_aunque_acabe_despues_de_callar():
    said = "Mañana se espera lluvia. ¿Prefiere gas o bomba de calor?"
    assert _oye(said, ("speech", "", True), ("final", "gas o bomba de calor", False)) == ([], 0)       # la cola del altavoz
    assert _oye(said, ("speech", "", False), ("final", "gas", False)) == (["gas"], 0)                   # Albert contesta con sus palabras
    assert _oye(said, ("speech", "", True), ("partial", "mañana al", True)) == ([], 0)                  # llega roto y no se corta solo
    assert _oye(said, ("speech", "", True), ("partial", "para ya", True))[1] == 1                       # a Albert sí le hace caso


def test_split_speaks_early():
    assert live.split("Son unas cuatrocientas mil personas, más o menos", True)[0] == "Son unas cuatrocientas mil personas,"
    assert live.split("Sí. Claro", True) == ("Sí.", " Claro") and live.split("a medias", False)[0] is None
    assert live.split("Vale 3.5 euros", False)[0] is None


def test_mcp_needs_the_live_key(api):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    assert api.post("/mcp", json=body).status_code == 401
    assert api.post("/mcp", json=body, headers={"Authorization": "Bearer x"}).status_code == 401
    assert api.post("/mcp", json=body, headers={"Origin": "http://localhost:8787"}).status_code == 403


def test_voice_socket_needs_pairing(api):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect) as e, api.websocket_connect("ws://localhost:8787/ws/voice", headers={"origin": "http://localhost:8787", "cookie": "jarvis_session=falsa"}) as w:
        w.receive_json()
    assert e.value.code == 4401
