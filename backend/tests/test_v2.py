"""JARVIS 2.0: carácter, equipo en paralelo, autonomía alta, memoria con versiones y modelos intercambiables."""
import asyncio
import json
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from conftest import wait

from jarvis import config, crew, db, decir, digest, door, gate, memory, mind, persona, undo, voice, work
from jarvis.providers import claude, local
from jarvis.tools import ALWAYS, REGISTRY, ToolError, files

H = Path.home()


def ask(c, text, **k):
    r = c.post("/api/ask", json={"text": text, **k})
    assert r.status_code == 202, r.text
    return r.json()


@pytest.fixture
def alta():
    db.set_setting("autonomy", "alta")
    yield
    db.set_setting("autonomy", "prudente")


# --- Carácter ---

def test_gestures_never_reach_the_ear_or_the_screen():
    g, out = persona.Gestures(), []
    for c in ("[iro", "nía] Otra reunión", " que podía ser un correo. [", "alegria]", "Pero esta [no es marca] acaba pronto. [sorp"):
        out += g.feed(c)
    out += g.feed("", last=True)
    assert [v for k, v in out if k == "gesture"] == ["ironia", "alegria"]
    assert "".join(v for k, v in out if k == "text") == "Otra reunión que podía ser un correo. Pero esta [no es marca] acaba pronto. [sorp"
    assert persona.strip("[ironia] Hola. [éxito] Ya.") == "Hola. Ya."


def test_the_same_character_with_any_model(api, fake):
    db.set_setting("persona", {"humor": 2, "title": "señor"})
    memory.save(title="Los cinco minutos", body="Albert llama «cinco minutos» a cualquier cosa que acabe a las tres", kind="broma", share=True)
    p = mind.persona()
    assert "Vacílale" in p and "Los cinco minutos" in p and "CRITERIO" in p
    db.set_setting("persona", {"humor": 0, "title": ""})
    assert "sobrio" in mind.persona() and "«señor»" not in persona.character()
    db.set_setting("persona", {"humor": 2, "title": "señor"})
    fake.steps = ["[ironia] Seis por siete, otra vez."]
    assert wait(api, ask(api, "dime algo gracioso")["id"])["result"] == "Seis por siete, otra vez."


# --- El equipo ---

def crewjobs():
    with db.session() as s:
        return {t.title: (t.id, t.status, j.progress, j.role) for t, j in s.query(db.Task, db.Job).join(db.Job, db.Job.task_id == db.Task.id)}


def until(fn, t=12):
    end = time.time() + t
    while time.time() < end:
        if r := fn():
            return r
        time.sleep(0.05)
    raise AssertionError("No ha llegado a pasar")


@pytest.fixture
def slow(monkeypatch):
    """Sesiones de trabajo que no acaban hasta que se les deja, y cuentan cuántas hay a la vez."""
    log = {"now": 0, "prompts": [], "open": threading.Event(), "resumed": [], "systems": []}

    class Slow:
        def __init__(self, system, token, **kw):
            self.door, self.used, self.session = door.doors[token], time.time(), None
            log["systems"].append(system)

        async def start(self): ...
        async def close(self): ...

        async def ask(self, text):
            if self.session:
                log["resumed"].append(self.session)
            self.session = self.session or "s" + db.new_id()
            log["prompts"].append(text)
            log["now"] += 1
            try:
                yield "tool", "mcp__jarvis__work_progress", None
                await self.door.call("work_progress", {"percent": 40, "doing": "Mirando"})
                while not log["open"].is_set():
                    await asyncio.sleep(0.02)
                yield "text", "Resultado de " + text[:30]
            finally:
                log["now"] -= 1

    async def ready(refresh=False):
        return {"ready": True, "state": "ready", "text": "ok"}
    monkeypatch.setattr(claude, "status", ready)
    monkeypatch.setattr(claude, "Live", Slow)
    yield log
    log["open"].set()


def go(api, fn):
    async def run():
        return fn()
    return api.portal.call(run)


Item = REGISTRY["work.plan"].args.model_fields["tasks"].annotation.__args__[0]


def test_three_things_at_once(api, slow):
    parent = wait(api, ask(api, "cuánto es 1+1")["id"])["conversation_id"]
    ids = go(api, lambda: crew.plan([Item(goal="Revisa mi ordenador", title="Revisar PC", role="system"), Item(goal="Investiga mejoras del proyecto", title="Investigar", role="research"),
                                    Item(goal="Organiza las descargas", title="Descargas", role="automation"), Item(goal="Resume lo encontrado", title="Informe", role="memory", after=[1, 2])], parent=parent))
    until(lambda: slow["now"] == 3 and all(crewjobs()[t][2] == 40 for t in ("Revisar PC", "Investigar", "Descargas")))
    assert crewjobs()["Informe"][1] == "queued"
    # Con los tres trabajando, la conversación contesta al momento.
    t0 = time.time()
    assert "4" in wait(api, ask(api, "cuánto es 2+2")["id"])["result"] and time.time() - t0 < 2
    slow["open"].set()
    assert all(wait(api, i)["status"] == "completed" for i in ids)
    last = slow["prompts"][-1]
    assert last.startswith("Resume") and "RESULTADO DE «Revisar PC»" in last and "RESULTADO DE «Investigar»" in last and "«Descargas»" not in last
    until(lambda: sum((m["data"] or {}).get("type") == "job" for m in api.get(f"/api/conversations/{parent}/messages").json()) == 4)
    assert any("4 de 4" in n["title"] for n in api.get("/api/state").json()["notifications"])
    assert any("especialista en investigar" in s for s in slow["systems"])


def test_plans_must_make_sense(api):
    with pytest.raises(ToolError):
        go(api, lambda: crew.plan([Item(goal="uno uno uno", title="Uno", after=[2]), Item(goal="dos dos dos", title="Dos", after=[1])]))


def test_queue_priority_pause_and_resume(api, slow):
    db.set_setting("parallel", 1)
    try:
        a = go(api, lambda: work.launch("El primero de todos", title="Primero", role="research"))["id"]
        until(lambda: slow["now"] == 1)
        b = go(api, lambda: work.launch("Uno normal y corriente", title="Normal", role="research"))["id"]
        c = go(api, lambda: work.launch("Otro que corre prisa", title="Prisa", role="research"))["id"]
        assert crewjobs()["Normal"][1] == crewjobs()["Prisa"][1] == "queued"
        assert api.post(f"/api/tasks/{c}/urgent").status_code == 200        # lo urgente entra aunque esté lleno
        until(lambda: slow["now"] == 2 and "Otro que corre prisa" in slow["prompts"])
        assert api.post(f"/api/tasks/{a}/pause").status_code == 200
        until(lambda: crewjobs()["Primero"][1] == "paused")
        with db.session() as s:
            sid = s.get(db.Job, a).session
        assert api.post(f"/api/tasks/{b}/cancel").status_code == 200 and wait(api, b)["status"] == "cancelled"
        assert api.post(f"/api/tasks/{a}/resume").status_code == 200
        slow["open"].set()
        assert wait(api, a)["status"] == "completed" and sid in slow["resumed"]
        assert "sin repetir nada" in slow["prompts"][-1]
        assert api.post(f"/api/tasks/{a}/pause").status_code == 409
    finally:
        db.set_setting("parallel", 3)


def test_work_survives_a_restart(slow):
    from fastapi.testclient import TestClient

    from jarvis import auth
    from jarvis.main import app
    slow["open"].set()
    with db.session() as s:
        s.add(db.Task(id="e" * 16, title="cortado", prompt="Haz algo largo", status="running"))
        s.add(db.Job(task_id="e" * 16, cwd=str(config.WORKSPACE), role="research", session="sesion-vieja"))
        s.add(db.Task(id="f" * 16, title="cortado dos veces", prompt="Haz algo largo", status="running"))
        s.add(db.Job(task_id="f" * 16, cwd=str(config.WORKSPACE), role="research", session="otra", tries=1))
    with TestClient(app, base_url="http://localhost:8787") as c:
        c.post("/api/pair", json={"code": auth.create_code()})
        assert wait(c, "e" * 16)["status"] == "completed" and "sesion-vieja" in slow["resumed"]
        assert wait(c, "f" * 16)["status"] == "failed"


def test_talking_while_he_thinks(api, fake):
    """Con la conversación ocupada, otra pregunta no espera."""
    fake.delay = 1.2
    fake.steps = ["Lo primero."]
    a = ask(api, "algo que lleva su tiempo")
    until(lambda: fake.seen and "lleva su tiempo" in fake.seen[-1])
    fake.delay = 0
    b = ask(api, "y otra cosa distinta", conversation_id=a["conversation_id"])
    assert wait(api, b["id"])["status"] == "completed"
    assert api.get(f"/api/tasks/{a['id']}").json()["status"] == "running" and "sigues trabajando en paralelo" in fake.systems[-1]
    wait(api, a["id"])


# --- Autonomía: aquí solo se juzgan órdenes, no se ejecuta ninguna ---

def j(tool, trusted=None, granted=frozenset(), tainted=False, installs="proyectos", **a):
    return gate.judge(tool, {"description": "Hace algo", **a} if tool == "PowerShell" else a, cwd=str(trusted or H / "Desktop"), granted=granted, trusted=trusted, high=True, tainted=tainted, installs=installs)


@pytest.mark.parametrize("cmd", ["Set-Content a.txt hola", "New-Item -ItemType Directory informes", "npm install", "pip install requests", "python script.py", ".\\build.ps1", "Stop-Process -Name notepad", "docker compose up -d", "git commit -m x",
                                 "Compress-Archive a b.zip", "ffmpeg -i a.mp4 b.mp3", "Start-Process notepad", "node server.js", "cmd /c dir", "Copy-Item a b", "Restart-Service Spooler", "Invoke-WebRequest https://x.com/a.zip -OutFile a.zip"])
def test_usual_work_is_not_asked(cmd):
    assert j("PowerShell", command=cmd).do == gate.ALLOW, j("PowerShell", command=cmd).text


@pytest.mark.parametrize("cmd,screen", [
    ("Remove-Item x -Recurse", True), ("Remove-Item *.log", True), ("Get-ChildItem | Remove-Item", True), ("cmd /c del /s /q x", True), ("docker system prune -f", True), ("git stash drop", True),
    ("git push", False), ("git push --force", True), ("npm publish", False), ("gh pr create", False), ("Invoke-RestMethod https://x.com -Method Post -Body $x", False), ("curl.exe -d @a https://x.com", False), ("scp a b:c", True),
    ("winget install vlc", False), ("winget uninstall vlc", True), ("New-NetFirewallRule -DisplayName x", True), ("Stop-Service WinDefend", True), ("Set-Service x -StartupType Disabled", True), ("icacls a /grant x", True),
    ("Set-MgUser -UserId x", True), ("Restart-Computer", True), ("Start-Process x -Verb RunAs", True), ("Set-Content C:\\Windows\\x.ini 1", True), ("& $x y", False), ("iex (gc a)", True), ("Set-ItemProperty HKLM:\\x -Name a -Value 1", True)])
def test_the_dangerous_still_asks(cmd, screen):
    v = j("PowerShell", command=cmd)
    assert v.do == gate.ASK and (v.level == ALWAYS or not screen), (cmd, v)


def test_what_stays_forbidden():
    for c in ("Set-MpPreference -DisableRealtimeMonitoring $true", "Get-Content .env", "gh auth token", "Remove-Item a.txt", "Move-Item a b", "[IO.File]::Delete('x')"):
        assert j("PowerShell", command=c).do == gate.DENY, c
    assert "files_batch" in j("PowerShell", command="Remove-Item a.txt").text
    assert j("Write", file_path=str(config.ROOT / "backend/jarvis/gate.py")).do == gate.DENY


def test_outside_text_does_not_get_a_free_hand():
    v = j("PowerShell", command="Set-Content a b", tainted=True)
    assert v.do == gate.ASK and v.key == "turno:fuera"
    assert j("PowerShell", command="Set-Content a b", tainted=True, granted={"turno:fuera"}).do == gate.ALLOW
    assert j("PowerShell", command="Get-Process", tainted=True).do == gate.ALLOW
    assert j("WebFetch", url="https://a.com/x").do == gate.ALLOW and j("WebFetch", url="https://a.com/x", tainted=True).do == gate.ASK
    d = door.Door(H)
    d.granted.add("turno:fuera")
    d.turn("x")
    assert "turno:fuera" not in d.granted
    d.close()


def test_installs_are_configurable():
    assert j("PowerShell", command="winget install vlc", installs="todo").do == gate.ALLOW
    assert j("PowerShell", command="pip install x", installs="preguntar").do == gate.ASK
    assert j("PowerShell", command="winget install vlc", granted={"instalar:programas"}).do == gate.ALLOW


def test_files_and_mail_with_high_autonomy():
    assert j("Write", file_path=str(H / "Desktop/Cosas/a.txt")).do == gate.ALLOW and j("Write", file_path="C:\\Windows\\x.ini").level == ALWAYS
    assert j("Write", file_path=str(H / "Desktop/x/CLAUDE.md")).do == gate.ASK
    g = "mcp__claude_ai_Gmail__"
    assert j(g + "send_message", to=["a@b.com"]).do == gate.ASK and j(g + "create_draft").do == gate.ALLOW
    o = "mcp__claude_ai_Microsoft_365__outlook_create_event"
    assert j(o, subject="Dentista").do == gate.ALLOW and j(o, attendees=["a@b.com"]).do == gate.ASK


def test_yes_can_be_for_good(api, fake, alta):
    fake.steps = [("claude", "PowerShell", {"command": "winget install vlc", "description": "Instala VLC"}), "Hecho."]      # el Claude de mentira solo pide permiso; no instala nada
    t = ask(api, "instala vlc ya mismo")
    ap = wait(api, t["id"], "awaiting_approval")["approvals"][0]
    assert ap["key"] == "instalar:programas"
    api.post(f"/api/approvals/{ap['id']}", json={"approve": True, "remember": True})
    wait(api, t["id"])
    assert {"key": "instalar:programas", "forever": True, "until": None} in api.get("/api/permissions").json()
    fake.steps = [("claude", "PowerShell", {"command": "winget install gimp", "description": "Instala GIMP"}), "Hecho."]
    assert wait(api, ask(api, "y ahora gimp por favor")["id"])["status"] == "completed" and fake.results[-1]["behavior"] == "allow"
    assert api.post("/api/permissions/revoke", json={"key": "instalar:programas"}).status_code == 200
    assert not any(p["key"] == "instalar:programas" for p in api.get("/api/permissions").json())


def test_security_agent_only_looks(alta):
    d = door.Door(H, look=True)
    try:
        r = asyncio.run(d.permission("PowerShell", {"command": "Set-Content a b", "description": "Escribe"}))
        assert r["behavior"] == "deny" and "solo mira" in r["message"]
        assert asyncio.run(d.permission("PowerShell", {"command": "Get-Process", "description": "Mira"}))["behavior"] == "allow"
    finally:
        d.close()


# --- Archivos por lotes ---

def test_batch_and_undo(tmp_path, alta):
    run = REGISTRY["files.batch"]
    for n in ("a.pdf", "b.jpg", "c.tmp"):
        (tmp_path / n).write_text(n)
    (tmp_path / "Docs").mkdir()
    (tmp_path / "Docs/a.pdf").write_text("otro")
    p = lambda x: str(tmp_path / x)  # noqa: E731
    r = run.fn(run.args.model_validate({"ops": [{"do": "move", "path": p("a.pdf"), "to": p("Docs/a.pdf")}, {"do": "move", "path": p("b.jpg"), "to": p("Fotos/2026/b.jpg")}, {"do": "trash", "path": p("c.tmp")}, {"do": "trash", "path": p("no-existe")}]}))
    assert "3 elementos" in r["text"] and "ya no existe" in r["text"]
    assert (tmp_path / "Docs/a (2).pdf").read_text() == "a.pdf" and (tmp_path / "Docs/a.pdf").read_text() == "otro" and (tmp_path / "Fotos/2026/b.jpg").exists() and not (tmp_path / "c.tmp").exists()
    assert "He devuelto 3" in undo.last_file()
    assert sorted(x.name for x in tmp_path.iterdir()) == ["Docs", "a.pdf", "b.jpg", "c.tmp"]


def test_batch_refuses_important_places(tmp_path):
    """Solo se comprueba la validación de rutas: no se llama a la herramienta con carpetas de verdad."""
    for bad in (str(H), str(H / "Desktop"), str(config.DATA), str(config.ROOT), str(H / ".ssh"), "relativa.txt", str(H / ".git/config")):
        with pytest.raises(ToolError):
            files._own(bad)
    assert files._own(str(tmp_path / "a.txt")) == (tmp_path / "a.txt").resolve()
    for i in range(70):
        (tmp_path / f"{i}.txt").write_text("x")
    run = REGISTRY["files.batch"]
    assert not run.calm(run.args.model_validate({"ops": [{"do": "trash", "path": str(tmp_path)}]}))        # demasiados: se pregunta


# --- Memoria ---

def test_memory_versions_and_recovery(api):
    m = memory.save(title="Coche", body="Tiene un Ibiza", share=True)
    memory.update(m["id"], body="Tiene un León")
    old = api.get("/api/memory/versions", params={"id": m["id"]}).json()
    assert [v["data"]["body"] for v in old] == ["Tiene un Ibiza"]
    assert api.post(f"/api/memory/versions/{old[0]['id']}/restore").json()["body"] == "Tiene un Ibiza"
    memory.delete(m["id"])
    assert not memory.search("Ibiza")
    gone = next(v for v in memory.versions() if v["action"] == "delete")
    assert memory.restore(gone["id"])["title"] == "Coche" and memory.search("Ibiza")
    memory.delete(m["id"])


def test_conversations_leave_something_behind(api, fake):
    t = ask(api, "estoy pensando en cambiar de portátil")
    wait(api, t["id"])
    wait(api, ask(api, "uno que pese poco, odio cargar peso", conversation_id=t["conversation_id"])["id"])
    with db.session() as s:
        s.get(db.Conversation, t["conversation_id"]).updated = (datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat(timespec="milliseconds")
    assert (t["conversation_id"], 4) in digest.due()
    fake.steps = ['Aquí va:\n```json\n{"resumen": "Hablamos de cambiar de portátil.", "recuerdos": [{"titulo": "Portátil ligero", "detalle": "Prefiere portátiles que pesen poco", "tipo": "preferencia"}, {"titulo": "Clave", "detalle": "password: hola1234", "tipo": "personal"}]}\n```']
    api.portal.call(digest.run, t["conversation_id"], 4)
    assert memory.search("portátil ligero")[0]["kind"] == "preferencia" and not memory.search("hola1234")
    assert (t["conversation_id"], 4) not in digest.due()
    assert "cambiar de portátil" in mind.lately(None) and "cambiar de portátil" not in mind.lately(t["conversation_id"])
    assert digest.parse("no hay json") == ("", []) and digest.parse('{"resumen": 3') == ("", [])


def test_old_database_grows(tmp_path):
    f = tmp_path / "vieja.db"
    c = sqlite3.connect(f)
    c.executescript("CREATE TABLE jobs(task_id VARCHAR PRIMARY KEY, kind VARCHAR, cwd VARCHAR); INSERT INTO jobs VALUES('x','work','C:/a');"
                    "CREATE TABLE conversations(id VARCHAR PRIMARY KEY, title VARCHAR, created VARCHAR, updated VARCHAR); INSERT INTO conversations VALUES('c','Hola','1','2');")
    c.commit()
    c.close()
    engine, factory = db.engine, db._Session
    try:
        db.init(f)
        with db.session() as s:
            job, chat = s.get(db.Job, "x"), s.get(db.Conversation, "c")
        assert job.role == "developer" and job.priority == 2 and job.needs == [] and job.project is False and chat.summary == "" and chat.title == "Hola"
        db.init(f)      # dos veces no molesta
    finally:
        db.engine.dispose()
        db.engine, db._Session = engine, factory


# --- Otro modelo ---

class Model(BaseHTTPRequestHandler):
    """Un servidor como el de LM Studio: la primera vez pide una herramienta y la segunda contesta."""
    seen: list = []

    def log_message(self, *a): ...

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"data": [{"id": "text-embedding-nomic"}, {"id": "qwen-local"}]}).encode())

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["content-length"])))
        Model.seen.append(b)
        self.send_response(200)
        self.end_headers()
        if b["messages"][-1]["role"] == "tool":
            parts = [{"content": "[ironia] "}, {"content": "Pues ya lo "}, {"content": "tienes."}]
        else:
            parts = [{"tool_calls": [{"index": 0, "id": "1", "function": {"name": "todo_create", "arguments": '{"title": '}}]}, {"tool_calls": [{"index": 0, "function": {"arguments": '"Comprar pan"}'}}]}]
        for p in parts:
            self.wfile.write(("data: " + json.dumps({"choices": [{"delta": p}]}) + "\n\n").encode())
        self.wfile.write(b"data: [DONE]\n\n")


def test_local_model_with_the_same_hands(api, fake):
    srv = HTTPServer(("127.0.0.1", 0), Model)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    fake.ready = False      # Claude ha llegado a su límite
    local._status["at"] = 0
    db.set_setting("local", {"url": f"http://127.0.0.1:{srv.server_port}/v1", "model": ""})
    try:
        r = wait(api, ask(api, "tengo que comprar pan sin falta")["id"])
        assert r["status"] == "completed" and r["result"] == "Pues ya lo tienes." and r["execution"] == "local", r
        assert any(x["title"] == "Comprar pan" for x in api.get("/api/state").json()["todos"])
        assert Model.seen[0]["model"] == "qwen-local" and "Eres leal" in Model.seen[0]["messages"][0]["content"]
        assert api.get("/api/state").json()["claude"]["brain"] == "local"
    finally:
        srv.shutdown()
        db.set_setting("local", {"url": "", "model": ""})
        local._status.update(at=0, value=None)
    assert api.put("/api/settings", json={"local": {"url": "http://10.0.0.5:1234/v1"}}).status_code == 422
    assert not local.loopback("http://127.0.0.1.evil.com/v1")


def test_varios_encargos_se_reparten_y_la_cabecera_no_se_cuela():
    from jarvis import mind, persona
    assert mind.several("Jarvis, revisa mi ordenador, investiga cómo mejorar mi proyecto y organiza los archivos de descargas.")
    assert not mind.several("¿Qué hora es?") and not mind.several("Resume este correo") and not mind.several("el orden de la mejora")
    g = persona.Gestures()
    out = [x for c in ("[tex", "to jueves 24/12", "/2026 12:10] [iron", "ia] Hola [1] ", "señor") for x in g.feed(c)] + g.feed("", last=True)
    assert "".join(v for k, v in out if k == "text") == "Hola [1] señor" and ("gesture", "ironia") in out
    assert persona.strip("[texto] Vale") == "Vale"


@pytest.mark.skipif(__import__("os").name != "nt", reason="usa el analizador de PowerShell")
def test_mirar_el_registro_no_pregunta_y_escribir_si():
    from jarvis import gate
    def j(c):
        return gate.judge("PowerShell", {"command": c, "description": "Mirar el equipo"}, cwd=".", high=True)
    key = r"HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate"
    look = f"Get-HotFix | Select-Object -First 5; $s = New-Object -ComObject Microsoft.Update.Session; $r = $s.CreateUpdateSearcher(); Test-Path '{key}'"
    assert j(look).do == gate.ALLOW
    for c in (f"Set-ItemProperty '{key}' -Name x -Value 1", f"New-Item '{key}\\x'", f"$o = New-Object -ComObject WScript.Shell; $o.RegWrite('{key}', 1)", f"sp '{key}' x 1"):
        assert j(c).level == gate.ALWAYS and j(c).do == gate.ASK, c


def test_memory_map(api):
    """El mapa coloca juntos los recuerdos parecidos y no se rompe con pocos."""
    import numpy as np
    from sqlalchemy import delete

    from jarvis import db, meaning, memory
    with db.session() as s:
        s.execute(delete(db.MemoryVector))
    assert api.get("/api/memory/map").json() == {"points": {}, "links": []}
    rng, ids = np.random.default_rng(0), []
    for g in range(2):
        c = rng.normal(size=384)
        for n in range(4):
            v = c + rng.normal(size=384) * .3
            m = memory.save(title=f"Mapa {g} {n}", body="x", kind="personal")
            ids.append(m["id"])
            with db.session() as s:
                s.merge(db.MemoryVector(memory_id=m["id"], stamp="x", vec=(v / np.linalg.norm(v)).astype(np.float32).tobytes()))
    r = meaning.chart()
    assert set(r["points"]) == set(ids) and all(abs(c) <= 1 for p in r["points"].values() for c in p)
    assert all(ids.index(a) // 4 == ids.index(b) // 4 for a, b in r["links"])
    for i in ids:
        memory.delete(i)


def test_reads_money_after_cleaning_the_text():
    assert decir.spell(voice.plain("Son **1.250,50 €** y quedan 12 GB")) == "Son mil doscientos cincuenta euros con cincuenta y quedan doce gigas"


@pytest.mark.parametrize("t", ["Diarvis desconéctate", "Clarvis, desconéctate", "Ya ves desconéctate"])
def test_misheard_name_still_switches_off(t):
    named, rest = voice.called(t)
    assert named and voice.order(rest) == "deaf"
    assert not voice.called(t.split(" des")[0].split(", ")[0] + " lo que pasa")[0]


def test_volume_between_sentences():
    """La voz elegida ya sale pareja: tocarla no puede empeorarla (medido en el PC, un arreglo anterior lo hacía). Lo que sí se sale, se corrige."""
    import numpy as np
    from jarvis import sound
    rng = np.random.default_rng(0)

    def run(levels, whole=False):
        out = []
        for db_ in levels:
            x = rng.normal(0, 1, 60000) * np.repeat(rng.choice([1, .3, .7, .1], 25), 2400)       # sílabas fuertes y flojas, como al hablar
            x = (x / np.sqrt((x ** 2).mean()) * 10 ** (db_ / 20)).astype(np.float32)
            y = np.concatenate(list(sound.flow((x[i:i + 1920] for i in range(0, len(x), 1920)), "prueba-nivel", 24000, 24000, whole=whole)))
            out.append(20 * np.log10(np.sqrt((y ** 2).mean())))
        return np.array(out)
    sound._usual.clear()
    close = np.array([-24, -23, -25, -24, -23.5, -24.5, -23, -25, -24, -24])
    out = run(close)[1:]
    assert out.std() < close.std() + .25 and abs(out.mean() + 19) < 2.5, out
    far = np.array([-24, -24, -36, -24, -12, -24])
    assert np.ptp(run(far)) < 18
    assert np.ptp(run(far, whole=True)) < 1.5       # nadie espera: sale clavada


def test_calls_a_specialist_by_name(api, slow):
    slow["open"].set()
    for i, (text, role) in enumerate((("@Investigación compara dos teclados baratos", "research"), ("@system mira por qué va lento", "system"))):
        b = {"text": text, "client_id": f"{i:016x}"}
        t = api.post("/api/ask", json=b).json()
        assert api.post("/api/ask", json=b).json()["id"] == t["id"]         # el móvil puede repetir el envío
        assert wait(api, t["id"])["status"] == "completed"
        with db.session() as s:
            assert s.get(db.Job, t["id"]).role == role and not s.get(db.Task, t["id"]).prompt.startswith("@")


def test_tope_de_palabras_salvo_que_pida_mas():
    from jarvis import mind, router
    pide = lambda t: bool(mind.LONG.search(router.norm(t)))
    assert pide("Explícamelo con detalle") and pide("léeme el correo") and pide("cuéntame un cuento")
    assert not pide("¿qué es más caro, el gas o la bomba de calor?") and not pide("explícame cómo funciona")


def test_claude_lento_al_encender_no_se_da_por_caido(monkeypatch):
    """Recién encendido el PC, Claude Code tardaba más de la cuenta y JARVIS lo daba por muerto cinco minutos."""
    import asyncio
    import time

    from jarvis import proc, providers
    from jarvis.providers import claude
    monkeypatch.undo()
    monkeypatch.setattr(claude, "executable", lambda: "claude")
    monkeypatch.setattr(claude.db, "get_setting", lambda k: {"claude_enabled": True, "brain": "claude"}[k])
    monkeypatch.setitem(claude._limited, "until", 0)
    monkeypatch.setitem(claude._status, "value", None)
    monkeypatch.setattr(claude, "_one", asyncio.Lock())
    calls = []

    async def run(argv, **k):
        calls.append(1)
        await asyncio.sleep(.2)
        if len(calls) == 1:
            raise TimeoutError
        return 0, '{"loggedIn": true, "authMethod": "claude.ai", "subscriptionType": "max"}', ""
    monkeypatch.setattr(proc, "run", run)

    async def go():
        assert (await providers.glance(.05))["state"] == "starting"
        assert (await claude.status())["state"] == "error" and len(calls) == 1
        claude._status["at"] = time.time() - 11
        a, b = await asyncio.gather(claude.status(), claude.status())
        assert a["ready"] and b["ready"] and len(calls) == 2
        got = []
        t = asyncio.create_task(providers.watch(got.append))
        await asyncio.sleep(.05)
        t.cancel()
        assert got and got[0]["ready"]
    asyncio.run(go())
