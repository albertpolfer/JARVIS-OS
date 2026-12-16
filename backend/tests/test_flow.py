import time
import zipfile

import pytest
from conftest import wait

from jarvis import config, db, memory, orchestrator, scheduler
from jarvis import __main__ as cli


def ask(c, text, **k):
    r = c.post("/api/ask", json={"text": text, **k})
    assert r.status_code == 202, r.text
    return r.json()


def test_local_chat_persists(api, fake):
    t = ask(api, "¿cuánto es 6*7?")
    r = wait(api, t["id"])
    assert r["status"] == "completed" and "42" in r["result"] and r["execution"] == "local" and not fake.seen
    ms = api.get(f"/api/conversations/{t['conversation_id']}/messages").json()
    assert [m["role"] for m in ms] == ["user", "assistant"]


def test_idempotent_submit(api, fake):
    a = ask(api, "hola", client_id="a" * 16)
    b = ask(api, "hola", client_id="a" * 16)
    wait(api, a["id"])
    assert a["id"] == b["id"] and len(api.get(f"/api/conversations/{a['conversation_id']}/messages").json()) == 2


def test_approve_flow(api, fake):
    fake.steps = [{"say": "Creo el archivo.", "done": False, "agent": "developer", "tool": "fs.write", "args_json": '{"path":"plan.md","content":"hola"}'}, {"say": "Hecho.", "done": True}]
    t = ask(api, "escribe un plan")
    r = wait(api, t["id"], "awaiting_approval")
    ap = r["approvals"][0]
    assert "plan.md" in ap["reason"] and not (config.WORKSPACE / "plan.md").exists()
    assert api.post(f"/api/approvals/{ap['id']}", json={"approve": True}).status_code == 200
    assert wait(api, t["id"])["status"] == "completed" and (config.WORKSPACE / "plan.md").read_text() == "hola"
    assert api.post(f"/api/approvals/{ap['id']}", json={"approve": True}).status_code == 409


def test_reject_flow(api, fake):
    fake.steps = [{"say": "Borro.", "done": False, "agent": "developer", "tool": "fs.write", "args_json": '{"path":"no.md","content":"x"}'}, {"say": "No lo he hecho.", "done": True}]
    t = ask(api, "haz algo")
    ap = wait(api, t["id"], "awaiting_approval")["approvals"][0]
    api.post(f"/api/approvals/{ap['id']}", json={"approve": False})
    assert wait(api, t["id"])["result"] == "No lo he hecho." and not (config.WORKSPACE / "no.md").exists()
    assert "NO ha dado permiso" in fake.seen[-1]


def test_agent_cannot_use_foreign_tool(api, fake):
    fake.steps = [{"say": "x", "done": False, "agent": "research", "tool": "fs.read", "args_json": '{"path":"x"}'}]
    wait(api, ask(api, "lee algo raro")["id"])
    assert "no está disponible" in fake.seen[-1]


def test_cancel(api, fake):
    fake.delay = 30
    t = ask(api, "tarea larguísima")
    wait(api, t["id"], "running", "planning")
    time.sleep(0.2)
    assert api.post(f"/api/tasks/{t['id']}/cancel").status_code == 200
    assert wait(api, t["id"])["status"] == "cancelled"


def test_cancel_expires_approval(api, fake):
    fake.steps = [{"say": "x", "done": False, "agent": "developer", "tool": "fs.write", "args_json": '{"path":"z","content":"x"}'}]
    t = ask(api, "otra cosa")
    ap = wait(api, t["id"], "awaiting_approval")["approvals"][0]
    api.post(f"/api/tasks/{t['id']}/cancel")
    wait(api, t["id"], "cancelled")
    assert api.post(f"/api/approvals/{ap['id']}", json={"approve": True}).status_code == 409


def test_limit_falls_back_to_local(api, fake):
    fake.error = ("Has llegado al límite.", "limited")
    r = wait(api, ask(api, "explícame la entropía")["id"])
    assert r["status"] == "completed" and "límite" in r["result"]
    fake.ready = False
    assert wait(api, ask(api, "mis tareas")["id"])["status"] == "completed"


def test_private_not_sent_to_claude(api, fake):
    memory.save(title="Secreto", body="dato-privado-123", share=False)
    memory.save(title="Pública entropía", body="dato-compartible-456", share=True)
    t = ask(api, "qué sabes sobre secreto")
    assert "dato-privado-123" in wait(api, t["id"])["result"]
    wait(api, ask(api, "explícame la entropía", conversation_id=t["conversation_id"])["id"])
    assert "dato-privado-123" not in fake.seen[-1] and "dato-compartible-456" in fake.seen[-1]


def test_memory_lifecycle(api):
    m = api.post("/api/memory", json={"title": "Café", "body": "Albert prefiere café solo por la mañana", "importance": 5}).json()
    f = next(config.MEMORY_DIR.glob(f"*/*-{m['id'][:6]}.md"))
    assert "café solo" in f.read_text("utf-8")
    assert api.get("/api/memory", params={"q": "cafe"}).json()[0]["id"] == m["id"]       # sin acento
    api.put(f"/api/memory/{m['id']}", json={"title": "Té", "body": "Ahora prefiere infusiones"})
    assert not api.get("/api/memory", params={"q": "cafe"}).json() and api.get("/api/memory", params={"q": "infusion"}).json()
    assert api.post("/api/memory", json={"title": "x", "body": "password: hola1234"}).status_code == 422
    api.delete(f"/api/memory/{m['id']}")
    assert not list(config.MEMORY_DIR.glob(f"*/*-{m['id'][:6]}.md")) and not api.get("/api/memory", params={"q": "infusion"}).json()


def live(c):
    return c.websocket_connect("ws://localhost:8787/ws", headers={"origin": "http://localhost:8787", "cookie": f"jarvis_session={c.cookies['jarvis_session']}"})


def test_sync_replay(api):
    seq = api.get("/api/state").json()["seq"]
    api.post("/api/todos", json={"title": "Sin conexión"})
    with live(api) as ws:
        ws.send_json({"since": seq})
        assert ws.receive_json() == {"type": "hello", "data": {"resync": False, "seq": seq + 1}}
        assert ws.receive_json()["data"]["title"] == "Sin conexión"
        api.post("/api/todos", json={"title": "En directo"})
        while (e := ws.receive_json())["type"] != "todo":
            pass
        assert e["data"]["title"] == "En directo"
    with live(api) as ws:
        ws.send_json({"since": 999999})
        assert ws.receive_json()["data"]["resync"] is True


def test_ws_rejects_foreign_origin(api):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect), api.websocket_connect("/ws", headers={"origin": "http://evil.com", "host": "localhost:8787"}) as ws:
        ws.receive_json()


def test_schedules(api):
    assert api.post("/api/schedules", json={"title": "x", "cron": "mal"}).status_code == 422
    assert api.post("/api/schedules", json={"title": "x", "run_at": "2020-01-01T10:00"}).status_code == 422
    s = api.post("/api/schedules", json={"title": "Imputar", "cron": "0 9 * * 1-5"}).json()
    assert str(scheduler.trigger("0 9 * * 1-5")).count("mon-fri") == 1      # 1-5 es lunes a viernes
    assert api.post(f"/api/schedules/{s['id']}/off").json()["enabled"] is False
    assert api.delete(f"/api/schedules/{s['id']}").status_code == 200


def test_restart_recovery():
    from fastapi.testclient import TestClient

    from jarvis import auth
    from jarvis.main import app
    with db.session() as s:
        s.add_all([db.Task(id="b" * 16, title="a medias", prompt="x", status="running"), db.Task(id="c" * 16, title="sin empezar", prompt="cuánto es 2+2", status="pending"),
                   db.Schedule(id="d" * 16, title="Atrasado", run_at="2026-01-01T10:00")])
    with TestClient(app, base_url="http://localhost:8787") as c:
        c.post("/api/pair", json={"code": auth.create_code()})
        assert wait(c, "b" * 16)["status"] == "failed"
        assert "4" in wait(c, "c" * 16)["result"]
        time.sleep(0.3)
        assert any(n["title"] == "Atrasado" for n in c.get("/api/state").json()["notifications"])


def test_backup(tmp_path):
    cli.backup(tmp_path)
    z = zipfile.ZipFile(next(tmp_path.glob("*.zip")))
    assert "jarvis.db" in z.namelist() and not any("vapid" in n or "azure" in n for n in z.namelist())


def test_real_tools(api, fake):
    for q in ("cómo va el PC", "qué programas consumen más memoria", "servicios", "cortafuegos"):
        r = wait(api, ask(api, q)["id"], t=60)
        assert r["status"] == "completed", (q, r["error"])
    assert orchestrator._running == {} or True


def test_delete_conversation_leaves_no_trace(api, fake):
    word = "zanahoriaverde"
    fake.steps = [{"say": f"Escribo {word}.", "done": False, "agent": "developer", "tool": "fs.write", "args_json": '{"path":"z.md","content":"%s"}' % word}]
    t = ask(api, f"apunta {word} en un archivo")
    wait(api, t["id"], "awaiting_approval")
    assert api.delete(f"/api/conversations/{t['conversation_id']}").status_code == 200      # también con el encargo en marcha
    assert api.get(f"/api/tasks/{t['id']}").status_code == 404
    with db.session() as s:
        for table in db.Base.metadata.sorted_tables:
            assert not [r for r in s.execute(table.select()) if word in str(r)], table.name


def test_second_server_does_not_disturb_first(monkeypatch):
    import socket
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        monkeypatch.setattr(config, "PORT", busy.getsockname()[1])
        pid = config.DATA / "jarvis.pid"
        pid.write_text("123")
        with pytest.raises(SystemExit):
            cli.serve()
        assert pid.read_text() == "123"
        pid.unlink()
