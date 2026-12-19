import asyncio
import os
import subprocess

import pytest
from fastapi.testclient import TestClient

from jarvis import auth, config, db, memory, notify, tools
from jarvis.main import app
from jarvis.providers import claude
from jarvis.tools import NeedsApproval, ToolError, files

run = asyncio.run


def test_unpaired_gets_nothing():
    with TestClient(app, base_url="http://localhost:8787") as c:
        assert c.get("/api/health").status_code == 200
        for p in ("/api/state", "/api/memory", "/api/audit", "/api/system", "/api/voice", "/api/agents/core/history", "/api/memory/export"):
            assert c.get(p).status_code == 401, p
        for p in ("/api/ask", "/api/devices/code", "/api/voice/wake/on", "/api/projects"):
            assert c.post(p, json={}).status_code == 401, p
        assert c.put("/api/settings", json={}).status_code == 401


def test_every_api_route_requires_device():
    public = {"/api/health", "/api/pair", "/api/{path:path}"}
    for r in app.routes:
        if getattr(r, "path", "").startswith("/api") and r.path not in public:
            assert any(d.call is auth.require for d in r.dependant.dependencies), r.path


def test_code_single_use_and_bruteforce():
    auth._fails.clear()
    with TestClient(app, base_url="http://localhost:8787") as c:
        code = auth.create_code()
        assert c.post("/api/pair", json={"code": code.lower()}).status_code == 200
        assert c.post("/api/pair", json={"code": code}).status_code == 401
        codes = [c.post("/api/pair", json={"code": "AAAAAAAAAA"}).status_code for _ in range(12)]
        assert codes[-1] == 429
    auth._fails.clear()


def test_host_and_origin(api):
    assert api.get("/api/health", headers={"host": "evil.com"}).status_code == 421
    assert api.post("/api/todos", json={"title": "x"}, headers={"origin": "http://evil.com"}).status_code == 403
    assert api.put("/api/settings", json={"hosts": ["evil.com"]}).status_code == 422


def test_cookie_flags():
    db.set_setting("hosts", ["pc.red.ts.net"])
    with TestClient(app, base_url="https://pc.red.ts.net") as c:
        h = c.post("/api/pair", json={"code": auth.create_code()}).headers["set-cookie"].lower()
        assert "httponly" in h and "samesite=strict" in h and "secure" in h
    db.set_setting("hosts", [])


def test_revoked_device(api):
    me = api.get("/api/state").json()["me"]
    assert api.delete(f"/api/devices/{me}").status_code == 200
    assert api.get("/api/state").status_code == 401


def test_static_no_traversal(api):
    for p in ("/../data/jarvis.db", "/..%2f..%2fdata%2fjarvis.db", "/%2e%2e/%2e%2e/backend/jarvis/config.py"):
        assert "SQLite" not in api.get(p).text and "ROOT =" not in api.get(p).text


@pytest.mark.parametrize("p", ["../jarvis.db", "C:/Windows/win.ini", "..\\..\\x", "a/../../jarvis.db", "\\\\servidor\\x", ".env", "sub/id_rsa", "clave.pem", "keeper-recovery-phrase.txt", "nota.txt:oculto"])
def test_paths_blocked(p):
    with pytest.raises(ToolError):
        files.safe(p)


@pytest.mark.skipif(os.name != "nt", reason="junctions")
def test_junction_escape():
    link = config.WORKSPACE / "atajo"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), os.environ["SystemRoot"]], check=True, capture_output=True)
    try:
        with pytest.raises(ToolError):
            files.safe("atajo/win.ini")
    finally:
        os.rmdir(link)


def test_roots_too_wide(api):
    for r in ("C:\\", os.path.expanduser("~"), os.environ.get("SystemRoot", "/usr"), str(config.DATA), str(config.DATA.parent), "relativa"):
        assert api.put("/api/settings", json={"roots": [r]}).status_code == 422, r


def test_changes_need_approval():
    for name, args in (("fs.write", {"path": "a.txt", "content": "x"}), ("fs.delete", {"path": "a.txt"}), ("app.launch", {"name": "notepad"}),
                       ("system.service_control", {"name": "Spooler", "action": "stop"}), ("docker.control", {"name": "x", "action": "stop"}), ("git.push", {"path": "."})):
        with pytest.raises(NeedsApproval):
            run(tools.execute(name, args))
    assert not (config.WORKSPACE / "a.txt").exists()


def test_always_level_cannot_be_automated(api):
    assert api.put("/api/settings", json={"auto_supervised": ["fs.delete"]}).status_code == 422
    db.set_setting("auto_supervised", ["fs.delete"])        # ni aunque alguien lo fuerce en la base de datos
    with pytest.raises(NeedsApproval):
        run(tools.execute("fs.delete", {"path": "a.txt"}))
    db.set_setting("auto_supervised", [])


def test_approval_is_bound_and_single_use():
    def approve(args):
        t = tools.REGISTRY["fs.write"]
        with db.session() as s:
            a = db.Approval(task_id="t1", tool="fs.write", args=args, args_hash=tools.args_hash(t, t.args(**args)), reason="", level="supervised", status="approved")
            s.add(a)
            s.flush()
            return a.id
    ok = {"path": "b.txt", "content": "bueno"}
    ap = approve(ok)
    for bad in ({"path": "b.txt", "content": "otro"}, {"path": "c.txt", "content": "bueno"}):
        with pytest.raises(NeedsApproval):
            run(tools.execute("fs.write", bad, task_id="t1", approval_id=ap))
    with pytest.raises(NeedsApproval):
        run(tools.execute("fs.write", ok, task_id="otro", approval_id=ap))
    run(tools.execute("fs.write", ok, task_id="t1", approval_id=ap))
    assert (config.WORKSPACE / "b.txt").read_text() == "bueno"
    with pytest.raises(NeedsApproval):
        run(tools.execute("fs.write", ok, task_id="t1", approval_id=ap))


def test_schema_injection():
    for name, args in (("system.service_control", {"name": "x'; Remove-Item C:\\ -Recurse", "action": "stop"}), ("powershell.query", {"query": "Get-Process"}),
                       ("script.run", {"name": "..\\x.ps1"}), ("docker.logs", {"name": "--help"}), ("calc", {"expression": "__import__('os')"}), ("system.status", {"x": 1})):
        with pytest.raises(ToolError):
            run(tools.execute(name, args))


def test_agent_tool_limits():
    with pytest.raises(ToolError):
        run(tools.execute("fs.write", {"path": "a", "content": "b"}, agent="research", allowed=("web.research",)))


def test_private_results_need_permission_for_cloud():
    db.set_setting("cloud_private", False)
    with pytest.raises(NeedsApproval):
        run(tools.execute("memory.search", {"query": "x"}, cloud=True))
    assert run(tools.execute("memory.search", {"query": "x"}))["private"]
    db.set_setting("cloud_private", True)


def test_secrets_never_stored():
    for b in ("mi contraseña de Gmail es Patata123", "api_key: abcd1234efgh", "ghp_abcdefghijklmnopqrstuvwxyz123456", "AccountKey=abc"):
        with pytest.raises(ValueError):
            memory.save(title="x", body=b)
    memory.delete(memory.save(title="Contraseñas", body="Uso Keeper como gestor de contraseñas")["id"])


def test_api_keys_removed_for_claude(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("CLAUDE_CODE_USE_BEDROCK", "1")
    assert {"ANTHROPIC_API_KEY", "CLAUDE_CODE_USE_BEDROCK"} <= claude._drop()


def test_push_endpoint_allowlist():
    assert notify.endpoint_ok("https://web.push.apple.com/abc")
    for u in ("http://web.push.apple.com/a", "https://127.0.0.1/x", "https://evil.com/push.apple.com", "https://xpush.apple.com.evil.com/"):
        assert not notify.endpoint_ok(u)


def test_audit_records_denials():
    with pytest.raises(ToolError):
        run(tools.execute("no.existe", {}, agent="core"))
    with db.session() as s:
        assert s.query(db.Audit).filter_by(tool="no.existe", outcome="denied").count() == 1


def test_web_de_documentacion_pasa_y_el_resto_pregunta():
    from jarvis import gate
    assert gate.judge("WebFetch", {"url": "https://docs.python.org/3/library/json.html"}, cwd=".").do == gate.ALLOW
    assert gate.judge("WebFetch", {"url": "https://evil.example/?d=" + "x" * 100}, cwd=".").do == gate.ASK
    assert gate.judge("WebFetch", {"url": "https://docs.python.org/?" + "x" * 100}, cwd=".").do == gate.ASK
