"""Conversación de voz continua.

El dispositivo envía el micrófono por /ws/voice. Aquí se transcribe mientras Albert habla, se responde en local
o con una sesión de Claude que queda abierta, y se devuelve la voz frase a frase. Albert puede interrumpir siempre.
Lo que piensa y hace está en mind.py; aquí solo está la conversación: oír, hablar, callarse y pedir un sí o un no.
"""
import asyncio
import json
import os
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor

from . import db, events, improve, mind, orchestrator, proc, router, tools, voice, work
from .door import Free
from .providers import ProviderError, claude
from .tools import REGISTRY, ToolError

TRACE = os.environ.get("JARVIS_TRACE")
IDLE = 90               # segundos de silencio antes de colgar y cerrar el micrófono
YES = re.compile(r"^(?:(?:si|vale|claro|venga|ok|okay|de acuerdo|adelante|sigue adelante|hazlo|dale|perfecto|por supuesto|permitido|te dejo|confirmo|confirmado)\b[ ,.]*)+(?:(?:hazlo|adelante|por favor|jarvis)[ ,.]*)*$")
NO = re.compile(r"^(no|nada|dejalo|cancela|cancelalo|mejor no|para)\b")
ACK = re.compile(r"^(?:(?:vale|ok|okay|bien|aja|si|gracias|perfecto|genial|de acuerdo|muy bien|claro|mm+|eh)[ ,.]*)+$")
HUSH = re.compile(r"^(?:(?:vale|ok|no|oye|jarvis)[ ,.]+)*(?:(?:para|calla|callate|silencio|esperar?|basta|un momento|ya)[ ,.]*)+(?:jarvis|por favor)?$")
BYE = re.compile(r"^(?:(?:vale|gracias|muchas gracias|nada mas|no)[ ,.]*)*(?:adios|hasta luego|hasta manana|eso es todo|nada mas|cuelga|puedes descansar|ya esta)(?:[ ,.]*(?:gracias|jarvis|por ahora))*$")
current: "Talk | None" = None


def words(t):
    return re.findall(r"[a-z0-9ñ]+", router.norm(t))


def echo(heard, said):
    """¿Lo que entra por el micrófono es la propia voz de JARVIS saliendo por el altavoz?"""
    h, s = words(heard), set(words(said))
    return bool(h) and sum(w in s for w in h) / len(h) > 0.6


def split(buf, first):
    """Saca de `buf` la siguiente parte que ya se puede decir. La primera sale antes, en la primera pausa."""
    m = re.search(r"[.!?…:]+[»\")]*(?=\s)|\n+", buf)
    if first and (c := re.search(r"[,;](?=\s)", buf)) and c.end() > 12 and (not m or c.end() < m.end()):
        m = c
    return (buf[:m.end()], buf[m.end():]) if m else (None, buf)


class Talk:
    def __init__(self, sock, device, conversation_id=None):
        self.sock, self.device, self.conversation_id = sock, device, conversation_id
        self.ear = None
        self.pool = ThreadPoolExecutor(1, "ear")
        self.gen = 0                    # sube al interrumpir: lo sintetizado antes ya no se envía
        self.tts = asyncio.Queue()
        self.sent, self.started = [], 0  # frases enviadas en este turno y cuántas han empezado a sonar
        self.playing, self.count = False, 0
        self.turn = None
        self.turn_text, self.turn_at = "", 0.0
        self.task = None
        self.approval = None
        self.notes = []                 # lo que Claude debe saber y no ha visto
        self.shown = None
        self.jobs = {}
        self.touched = time.time()
        self.lock = asyncio.Lock()
        self.state = ""
        self.ducked = False
        self.times = {}

    def trace(self, **ms):
        """Cuánto tarda cada parte. Si la respuesta tarda demasiado, queda apuntado para la próxima mejora."""
        self.times |= ms
        if "total" in ms:
            if TRACE:
                print("TIEMPOS", {k: round(v, 2) for k, v in self.times.items()}, flush=True)
            if ms["total"] > 3.5:
                improve.friction("respuesta lenta", f"{self.turn_text[:120]} ({ms['total']:.1f} s)")

    # --- Envío ---

    async def send(self, type_, **data):
        async with self.lock:
            await self.sock.send_json({"type": type_, **data})

    async def set_state(self, s):
        if s != self.state:
            self.state = s
            await self.send("state", value=s)

    def say(self, text):
        """Pone a decir un texto. Lo largo va por partes: la primera suena antes."""
        first = True
        while len(text) > 60 and (p := split(text, first))[0] and p[1].strip():
            self.tts.put_nowait((self.gen, p[0].strip()))
            text, first = p[1], False
        if voice.plain(text):
            self.tts.put_nowait((self.gen, text.strip()))

    async def _speaker(self):
        while True:
            gen, text = await self.tts.get()
            try:
                if gen == self.gen:
                    while self.ear and self.ear.on and not self.playing and self.ear.text:     # no hablar encima de Albert
                        await asyncio.sleep(0.03)
                    # Dos frases por delante bastan: preparar más gasta procesador justo cuando Albert puede interrumpir.
                    while gen == self.gen and self.playing and len(self.sent) - self.started >= 2:
                        await asyncio.sleep(0.05)
                    if gen != self.gen:
                        continue
                    first, t0 = not self.sent, time.time()
                    wav = await (asyncio.to_thread(voice.canned, text) if text in voice.CANNED else asyncio.to_thread(voice.speak, text, 4 if self.playing else 2))
                    if gen == self.gen:
                        async with self.lock:
                            self.sent.append(text)
                            if first and self.turn_at:
                                self.trace(voz=time.time() - t0, total=time.time() - self.turn_at)
                            self.playing, self.count = True, self.count + 1
                            await self.sock.send_json({"type": "say", "text": text, "gen": gen, "n": self.count})
                            await self.sock.send_bytes(wav)
            except voice.VoiceError as e:
                await self.send("error", text=str(e))
            finally:
                self.tts.task_done()

    # --- Vida de la conversación ---

    async def run(self):
        global current
        if current:
            await current.close("Has abierto la conversación en otro dispositivo.")
        current = self
        voice.busy = True
        proc.full_speed(True)
        self.say(random.choice(voice.CANNED[:3]))
        jobs = [asyncio.create_task(f()) for f in (self._speaker, self._idle, self._watch)]
        try:
            self.ear = await asyncio.get_running_loop().run_in_executor(self.pool, voice.Ear)
            jobs.append(asyncio.create_task(self._warm()))
            await self.set_state("listening")
            while True:
                m = await self.sock.receive()
                if m["type"] == "websocket.disconnect":
                    break
                if m.get("bytes"):
                    await self._audio(m["bytes"])
                elif m.get("text"):
                    await self._control(json.loads(m["text"]))
        finally:
            if current is self:
                current, voice.busy = None, False
                proc.full_speed(False)
            for j in jobs:
                j.cancel()
            if self.turn and not self.turn.done():
                self.turn.cancel()
                await asyncio.gather(self.turn, return_exceptions=True)
            self.pool.shutdown(wait=False)

    async def _warm(self):
        try:
            await mind.prepare(self.conversation_id)
        except (ProviderError, OSError):
            pass        # se volverá a intentar al preguntar, y entonces se dirá el motivo

    async def close(self, why=""):
        try:
            await self.send("end", text=why)
            await self.sock.close()
        except RuntimeError:
            pass

    async def _idle(self):
        while True:
            await asyncio.sleep(2)
            if self.playing or (self.turn and not self.turn.done()):
                self.touched = time.time()
            elif time.time() - self.touched > IDLE:
                await self.close("He cerrado el micrófono porque llevábamos un rato en silencio.")
                return

    async def _watch(self):
        """Cuenta de palabra los encargos que terminan, sin pisar lo que se esté diciendo."""
        q = events.subscribe(self.device.id)
        try:
            while True:
                e = await q.get()
                d = e["data"]
                if e["type"] == "task" and d["status"] in ("running", "planning"):
                    self.jobs[d["id"]] = True
                elif e["type"] == "approval" and d["status"] == "pending" and not (self.task and d["task_id"] == self.task["id"]):
                    while self.state != "listening" or self.approval or (self.ear and self.ear.on):
                        await asyncio.sleep(0.3)
                    if any(x["id"] == d["id"] for x in orchestrator.waiting()):
                        self.sent, self.started, self.approval = [], 0, d
                        self.say("Un trabajo necesita tu permiso. " + d["reason"])
                elif e["type"] == "task" and d["id"] in self.jobs and d["status"] in ("completed", "failed") and work.job(d["id"]):
                    self.jobs.pop(d["id"])
                    while self.state != "listening" or (self.ear and self.ear.on):
                        await asyncio.sleep(0.3)
                    good = d["status"] == "completed"
                    self.notes.append(f"El encargo «{d['title']}» ha terminado {'bien' if good else 'mal'}. Resultado: {(d['result'] or '')[:3000]}")
                    self.sent, self.started = [], 0
                    self.say(f"Ya está: {d['title']}. ¿Te lo resumo?" if good else f"No ha salido bien lo de {d['title']}. ¿Te cuento por qué?")
        finally:
            events.unsubscribe(q)

    async def _control(self, m):
        if m.get("type") == "started" and m.get("gen") == self.gen:
            self.started += 1
            await self.set_state("speaking")
        elif m.get("type") == "drained" and m.get("n") == self.count:
            self.playing = False
            self.touched = time.time()
            if self.tts.empty():
                await self.set_state("approval" if self.approval else "thinking" if self.turn and not self.turn.done() else "listening")
        elif m.get("type") == "hush":
            await self.interrupt()
            await self.set_state("listening")

    # --- Oír ---

    async def _audio(self, raw):
        import numpy as np
        x = np.frombuffer(raw[:voice.CHUNK * 2], np.int16)
        if len(x) != voice.CHUNK:
            return
        got = await asyncio.get_running_loop().run_in_executor(self.pool, self.ear.feed, x)
        # En cuanto Albert empieza a hablar, bajo la voz; si son palabras suyas y no eco, me callo del todo.
        if self.playing and not self.ducked and self.ear.on and self.ear.talked >= 3:
            self.ducked = True
            await self.send("duck", on=True)
        for kind, text in got:
            said = " ".join(self.sent[-4:])
            if kind != "speech" and self.playing and echo(text, said):
                continue
            if kind == "final" and self.ducked:
                self.ducked = False
                await self.send("duck", on=False)
            if kind == "partial":
                self.touched = time.time()
                await self.send("partial", text=text)
                # Dos palabras propias bastan para callarse; con una sola podría ser un ruido.
                if self.playing and self.approval and words(text):
                    await self.hush()
                elif self.playing and (len(words(text)) >= 2 or HUSH.match(router.norm(text))):
                    await self.interrupt()
            elif kind == "final" and text:
                await self.heard(text)
            elif kind == "final":
                await self.send("partial", text="")

    async def hush(self):
        self.gen += 1
        self.playing = False
        await self.send("stop", gen=self.gen)

    async def interrupt(self):
        """Se calla al instante y deja dicho a Claude hasta dónde se oyó."""
        cut = self.playing or not self.tts.empty()
        heard = " ".join(self.sent[:self.started])
        await self.hush()
        busy = self.turn and not self.turn.done()
        if busy:
            self.turn.cancel()
            await asyncio.gather(self.turn, return_exceptions=True)
        if cut and heard:
            self.notes.append(f"Albert te ha interrumpido. De tu respuesta solo oyó: «{heard[-300:]}»")
        return busy

    async def heard(self, text):
        self.touched = time.time()
        t = router.norm(text).strip(" ¿?¡!.,")
        if self.approval:
            if self.approval["level"] != tools.ALWAYS and self.playing:
                await self.hush()
            if YES.match(t) and self.approval["level"] == tools.ALWAYS:
                return self.say("Por seguridad, esto confírmalo en la pantalla.")
            if YES.match(t) or NO.match(t):
                await self.send("user", text=text)
                a, self.approval = self.approval, None
                orchestrator.decide(a["id"], bool(YES.match(t)), f"{self.device.name}, de palabra")
                return
            if (quick := router.match(text)) and "reply" in quick and quick["reply"] and "Cuándo" not in quick["reply"]:
                self.say(quick["reply"])        # una pregunta suelta no cancela el permiso que espera
                return
            if self.task and self.approval["task_id"] == self.task["id"]:
                orchestrator.decide(self.approval["id"], False, f"{self.device.name}, cambió de tema")
            self.approval = None        # el permiso de un trabajo en segundo plano sigue esperando en pantalla
        waiting = self.turn and not self.turn.done() and not self.playing
        if waiting and ACK.match(t):        # «vale», «ajá»: me acompaña mientras busco, no cambia nada
            return
        if HUSH.match(t):
            await self.interrupt()
            return await self.set_state("listening")
        if BYE.match(t) or (re.match(r"(?:vale |venga |bueno )?(?:adios|hasta luego|hasta manana)\b", t) and len(t.split()) < 5):
            await self.interrupt()
            self.sent, self.started = [], 0
            self.say("Hasta luego, Albert.")
            await self.tts.join()
            for _ in range(50):
                if not self.playing:
                    break
                await asyncio.sleep(0.1)
            return await self.close()
        # Una pregunta rápida mientras Claude trabaja («¿qué hora es?») se contesta aparte, sin parar el encargo.
        if waiting and time.time() - self.turn_at > 3 and (hit := router.match(text)) and ("reply" in hit or REGISTRY[hit["tool"]].level == tools.AUTO):
            try:
                said = hit.get("reply") or (await tools.execute(hit["tool"], hit["args"], agent=hit["agent"], task_id=self.task["id"]))["text"]
            except ToolError as e:
                said = str(e)
            self.notes.append(f"Mientras trabajabas, Albert: {text} / JARVIS: {said[:300]}")
            return self.say(said[:300])
        # Si sigue hablando antes de que yo haya dicho nada, es la misma petición.
        unfinished = self.turn and not self.turn.done() and not self.started and time.time() - self.turn_at < 4
        previous = self.turn_text
        if (self.turn and not self.turn.done()) or self.playing:
            await self.interrupt()
        if unfinished:
            text = f"{previous} {text}"
        self.turn_text, self.turn_at, self.times = text, time.time(), {}
        self.sent, self.started, self.shown = [], 0, None
        await self.send("user", text=text)
        await self.set_state("thinking")
        self.turn = asyncio.create_task(self._turn(text))

    # --- Responder ---

    async def _turn(self, text):
        self.task = t = orchestrator.submit(text, self.conversation_id, "Voz", run=False)
        self.conversation_id = t["conversation_id"]
        row = orchestrator._set(t["id"], status="running", started=db.now())
        orchestrator._running[row.id] = asyncio.current_task()
        out, private, ok = [], False, "completed"
        try:
            hit = router.match(text)
            if hit and "reply" in hit:
                out.append(hit["reply"])
                self.say(hit["reply"])
                self.notes.append(f"Albert: {text} / JARVIS: {hit['reply']}")
            elif hit:
                orchestrator._set(row.id, agent=hit["agent"])
                orchestrator.log(row.id, f"Entendido en local. Uso {hit['tool']}.", hit["agent"])
                r = await orchestrator.local(row, Free(), hit, self)
                private = bool(r and r.get("private"))
                said = r["text"] if r else "De acuerdo, no lo hago."
                if r and r.get("visual"):
                    await self.visual(r["visual"])
                out.append(said)
                self.say(said if len(said) < 400 else said[:400].rsplit(" ", 1)[0] + "… El resto lo tienes en pantalla.")
                if not private or db.get_setting("cloud_private"):
                    self.notes.append(f"Albert: {text} / JARVIS: {said[:600]}")
            else:
                slow = asyncio.create_task(self._slow())
                try:
                    await self._ask(row, text, out)
                finally:
                    slow.cancel()
        except (ToolError, ProviderError) as e:
            ok = "failed"
            out.append(str(e))
            self.say(str(e))
        except asyncio.CancelledError:
            ok = "cancelled"
        except Exception as e:  # noqa: BLE001 - la conversación tiene que seguir
            ok = "failed"
            orchestrator.log(row.id, f"{type(e).__name__}: {e}")
            out.append("Algo ha fallado dentro de JARVIS. ¿Lo repites?")
            self.say(out[-1])
        finally:
            orchestrator._running.pop(row.id, None)
            orchestrator._expire(row.id)
            self.approval = None
        full = " ".join(x.strip() for x in out).strip()
        self._save(row, ok, full, private)
        if ok == "cancelled":
            return
        await self.tts.join()
        if not self.playing and self.turn is asyncio.current_task():
            await self.set_state("listening")

    async def _slow(self):
        """Si la respuesta tarda, una muletilla: el silencio parece que no ha oído."""
        await asyncio.sleep(2)
        if not self.sent and self.tts.empty():
            self.say(voice.CANNED[5])

    def _save(self, row, ok, text, private):
        if not orchestrator.exists(row.id):     # la conversación se ha borrado mientras hablábamos
            return
        if ok == "cancelled":
            text = " ".join(self.sent[:self.started])
            text = text + " …" if text else ""
        orchestrator.finish_voice(row, ok, text, self.shown, private)

    async def _ask(self, row, text, out):
        st = await claude.status()
        if not st["ready"]:
            raise ProviderError(f"{st['text']} Mientras tanto puedo abrirte programas, ver cómo va el PC y llevar tus tareas y recordatorios.")
        orchestrator._set(row.id, execution="cloud")
        head = mind.get(self.conversation_id)
        head.notes += self.notes
        self.notes, buf, first = [], "", True
        async for kind, v in head.think(row.id, text, self, spoken=True):
            if kind == "text":
                if "pensar" not in self.times:
                    self.trace(pensar=time.time() - self.turn_at)
                out.append(v) if not out else out.__setitem__(-1, out[-1] + v)
                buf += v
                while True:
                    part, buf = split(buf, first)
                    if not part:
                        break
                    self.say(part)
                    first = False
            elif kind == "tool":        # antes de esperar, se dice lo que ya haya
                if first and not buf.strip() and not self.sent and self.tts.empty():
                    buf = random.choice(voice.CANNED[3:5])
                self.say(buf)
                buf, first = "", True
                out.append("")
                if name := mind.label(v):
                    orchestrator.log(row.id, name)
                    await self.send("doing", text=name)
        self.say(buf)

    # --- Lo que pasa mientras Claude trabaja (door.Hear) ---

    async def asked(self, text, approval):
        self.approval = approval
        self.say(text)

    async def answered(self):
        self.approval = None
        await self.set_state("thinking")

    async def visual(self, data):
        self.shown = data
        await self.send("visual", data=data)
