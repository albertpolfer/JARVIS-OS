import os
import tempfile
import time

os.environ["JARVIS_DATA"] = tempfile.mkdtemp(prefix="jarvis-test-")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from jarvis import auth, db, door, recall, voice, work  # noqa: E402
from jarvis.main import app  # noqa: E402
from jarvis.providers import ProviderError, claude  # noqa: E402

db.init()
db.set_setting("vault", "")
db.set_setting("autonomy", "prudente")       # las pruebas de permisos nacieron con este nivel; el alto se prueba aparte (test_v2.py)
recall.CHATS = __import__("pathlib").Path(os.environ["JARVIS_DATA"]) / "chats"      # las pruebas no leen los chats ni los proyectos de Albert
work.DESK = recall.CHATS
voice._window = lambda: None        # las pruebas no abren la ventana de verdad


class Fake:
    """Claude de mentira: sigue un guion y usa la puerta real, con sus permisos."""

    def __init__(self):
        self.steps, self.seen, self.results, self.ready, self.error, self.delay = [], [], [], True, None, 0

    async def status(self, refresh=False):
        return {"ready": self.ready, "state": "ready" if self.ready else "limited", "text": "ok" if self.ready else "Límite alcanzado."}

    def live(self, system, token, **kw):
        return FakeLive(self, system, token, kw)


class FakeLive:
    """Pasos del guion: texto, ("jarvis", herramienta, datos) o ("claude", herramienta, datos)."""

    def __init__(self, fake, system, token, kw):
        self.f, self.system, self.door, self.kw, self.used, self.session = fake, system, door.doors[token], kw, time.time(), None
        fake.systems = [*getattr(fake, "systems", []), system]

    async def start(self): ...
    async def close(self): ...

    async def ask(self, text):
        import asyncio
        self.f.seen.append(text)
        await asyncio.sleep(self.f.delay)
        if self.f.error:
            raise ProviderError(*self.f.error)
        steps, self.f.steps = self.f.steps or ["Fin."], []
        for s in steps:
            if callable(s):
                s(self)
            elif isinstance(s, str):
                yield "text", s
            else:
                name = ("mcp__jarvis__" if s[0] == "jarvis" else "") + s[1]
                yield "tool", name, None
                yield "tool", name, s[2]
                self.f.results.append(await (self.door.call(s[1], s[2]) if s[0] == "jarvis" else self.door.permission(s[1], s[2])))


@pytest.fixture
def fake(monkeypatch):
    f = Fake()
    monkeypatch.setattr(claude, "status", f.status)
    monkeypatch.setattr(claude, "Live", f.live)
    return f


@pytest.fixture
def api():
    with TestClient(app, base_url="http://localhost:8787") as c:
        assert c.post("/api/pair", json={"code": auth.create_code(), "name": "Pruebas"}).status_code == 200
        yield c


def wait(c, id_, *states, t=15):
    end = time.time() + t
    while time.time() < end:
        r = c.get(f"/api/tasks/{id_}").json()
        if r["status"] in (states or ("completed", "failed", "cancelled")):
            return r
        time.sleep(0.05)
    raise AssertionError(f"Sigue en {r['status']}: {r['logs']}")
