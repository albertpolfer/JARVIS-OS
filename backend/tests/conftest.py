import os
import tempfile
import time

os.environ["JARVIS_DATA"] = tempfile.mkdtemp(prefix="jarvis-test-")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from jarvis import auth, db, orchestrator  # noqa: E402
from jarvis.main import app  # noqa: E402
from jarvis.providers import ProviderError  # noqa: E402

db.init()


class Fake:
    """Proveedor de prueba: responde los pasos que se le indiquen y guarda lo que recibe."""
    execution = "cloud"

    def __init__(self):
        self.steps, self.seen, self.ready, self.error, self.delay = [], [], True, None, 0

    async def status(self, refresh=False):
        return {"ready": self.ready, "state": "ready" if self.ready else "limited", "text": "ok" if self.ready else "Límite alcanzado."}

    async def ask(self, prompt, *, system, schema=None, **_):
        import asyncio
        self.seen.append(prompt)
        await asyncio.sleep(self.delay)
        if self.error:
            raise ProviderError(*self.error)
        return {"text": "", "data": self.steps.pop(0) if self.steps else {"say": "Fin.", "done": True}}


@pytest.fixture
def fake(monkeypatch):
    f = Fake()
    monkeypatch.setattr(orchestrator, "provider", f)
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
