"""Conversación de voz continua.

El dispositivo envía el micrófono por /ws/voice. Aquí se transcribe mientras Albert habla, se responde en local
o con una sesión del modelo que queda abierta, y se devuelve la voz frase a frase. Albert puede interrumpir siempre.
Lo que piensa y hace está en mind.py; aquí solo está la conversación: oír, hablar, callarse y pedir un sí o un no.

Dos modos: «attention» (lo han llamado por su nombre: atiende y, tras unos segundos de silencio, vuelve a la espera)
y «talk» (conversación abierta). Cada petición es un Turn. Si llega otra cosa mientras una está a medias, la primera
sigue por detrás y se cuenta al acabar: hablar con él nunca espera a que termine de trabajar.
"""
import asyncio
import collections
import contextlib
import json
import os
import re
import threading
import time
from difflib import get_close_matches
from concurrent.futures import ThreadPoolExecutor

from . import crew, db, events, improve, initiative, mind, orchestrator, proc, quien, router, sound, tools, voice, work
from .door import Free
from .eco import LEARNT, Eco
from .providers import SWITCH, ProviderError
from .tools import REGISTRY, ToolError

IDLE = ("Nada urgente: esperándote.", "Ahora mismo, nada. Una rareza que conviene aprovechar.", "Mirando cómo no me pides nada. ¿Qué hacemos?")
DROPPED = ("Cancelado.", "Hecho, lo dejo.", "Fuera. Como si no lo hubieras dicho.")
BACK = ("Sigo con ello por detrás. ¿Qué más?", "Vale, lo llevo en segundo plano y te aviso.", "Me pongo con eso mientras hablamos.")
TRACE = os.environ.get("JARVIS_TRACE")
YES = re.compile(r"^(?:(?:si|vale|claro|venga|ok|okay|de acuerdo|adelante|sigue adelante|hazlo|dale|perfecto|por supuesto|permitido|te dejo|confirmo|confirmado)\b[ ,.]*)+(?:(?:hazlo|adelante|por favor|jarvis)[ ,.]*)*$")
# Lo que se le dice sobre su propio trabajo. Se entiende aquí: tiene que valer al momento, también con el modelo ocupado.
_PRE = r"^(?:(?:vale|ok|oye|jarvis|venga|pues|y|no)[ ,.]+)*"
_POST = r"(?:[ ,.]+(?:jarvis|por favor|ya|ahora(?: mismo)?|anda))*$"
DOING = re.compile(_PRE + r"(?:(?:que|en que) (?:estas haciendo|andas|haces)|(?:como|que tal) (?:vas|lo llevas)(?: con (?:eso|lo mio))?|sigues (?:ahi|con (?:eso|ello)))" + _POST)
DROP = re.compile(_PRE + r"(?:(?:cancela|anula|aborta)(?:lo|la)?|(?:cancela|anula|aborta|para|olvida|deja|dejate)(?: de)? (?:eso|(?:esa|ese|esta|la|el|lo)(?: ultim[ao])? (?:tarea|encargo|peticion|trabajo|ultimo|que estas haciendo|que te (?:he )?ped\w+)))" + _POST)
BEHIND = re.compile(_PRE + r"(?:(?:trabaja|sigue|hazlo|continua|ponlo|dejalo|dejala|ponte|ve haciendolo)(?: con (?:eso|ello))?(?: trabajando)? (?:en|de) (?:segundo plano|fondo)|(?:hazlo|sigue|ve) (?:por detras|mientras (?:tanto|hablamos)))" + _POST)
GO_ON = re.compile(_PRE + r"(?:continua|sigue|termina|acaba)(?: (?:hablando|contando(?:melo)?|por donde (?:ibas|estabas)|donde lo (?:dejaste|dejamos|dejabas)|con lo que (?:decias|estabas diciendo)|lo que (?:decias|estabas diciendo)))?" + _POST)
PACE = re.compile(_PRE + r"(?:habla|hablame|hables)(?: un poco)? (?:mas )?(alto|fuerte|bajo|bajito|flojo|despacio|lento|rapido|deprisa)(?: un poco)?" + _POST)
LESS = re.compile(_PRE + r"(?:no (?:me )?(?:molestes|interrumpas|avises)(?: (?:tanto|mas|hoy))?|(?:se|quiero que seas) mas discreto|(?:modo|ponte en modo) (?:no molestar|discreto)|avisame menos)" + _POST)
MORE = re.compile(_PRE + r"(?:(?:ten|toma|quiero que tengas) (?:mas )?(?:la )?iniciativa|(?:se|quiero que seas) mas proactivo|avisame mas|ya puedes (?:molestarme|avisarme))" + _POST)
CLIPPED = re.compile(r"^(?:d?e )?d?esc?uchar?(?:me|nos)(?:[ ,.]+(?:ya|jarvis|por favor))*$")       # «(para de) escucharme», con el principio tapado por su propia voz
NO = re.compile(r"^(no|nada|dejalo|cancela|cancelalo|mejor no|para)\b")
ACK = re.compile(r"^(?:(?:vale|ok|okay|bien|aja|si|gracias|perfecto|genial|de acuerdo|muy bien|claro|mm+|eh)[ ,.]*)+$")
HUSH = re.compile(r"^(?:(?:vale|ok|no|oye|jarvis)[ ,.]+)*(?:(?:para|calla|callate|silencio|esperar?|basta|un momento|ya)[ ,.]*)+(?:jarvis|por favor)?$")
# «No, espera, mejor el martes»: corrige lo que acaba de pedir. No es otra petición.
FIX = re.compile(r"^(?:(?:no|espera|perdona|para|ay|uy|bueno)[ ,.]+)*(?:mejor\b|en realidad\b|quiero decir\b|quise decir\b|queria decir\b|me refiero\b|me referia\b|digo\b|corrijo\b|cambia(?:lo)?\b|olvida(?:lo)?\b|deja(?:lo)?\b|eso no\b|no (?:hagas|era|es)\b|no[ ,.]+\w)")
BYE = re.compile(r"^(?:(?:vale|gracias|muchas gracias|nada mas|no)[ ,.]*)*(?:adios|hasta luego|hasta manana|eso es todo|nada mas|cuelga|puedes descansar|ya esta)(?:[ ,.]*(?:gracias|jarvis|por ahora))*$")
current: "Talk | None" = None
_late: set = set()       # lo que siguió trabajando después de colgar


def words(t):
    return re.findall(r"[a-z0-9ñ]+", router.norm(t))


def echo(heard, said, enough=0.56):
    """¿Lo que entra por el micrófono es la propia voz de JARVIS saliendo por el altavoz?"""
    h, s = words(heard), set(words(said))
    # Por el altavoz las palabras llegan rotas: «buenos» puede volver como «buenas» o «bueno». Las parecidas también cuentan.
    return bool(h) and sum(w in s or len(w) > 3 and bool(get_close_matches(w, s, 1, 0.72)) for w in h) / len(h) >= enough


def deafen():
    """Apaga el micrófono desde cualquier sitio: una frase escrita, una herramienta del modelo o un botón."""
    if current and current.loop:
        asyncio.run_coroutine_threadsafe(current.off(), current.loop)
    else:
        voice.stop_wake()
        events.emit("voice.off", {}, persist=False)


# «753 a. C.», «el Sr. Pérez», «1. Primero»: ese punto no acaba la frase.
ABBR = re.compile(r"(?:(?:^|[\s.(])(?:[^\W\d_]|sra?|dra?|uds?|n[uú]m|p[aá]g|art|aprox|ej|avda|ee|uu|min|m[aá]x|tel)|^\s*\d+)\.$", re.I)


def split(buf, first, flows=False):
    """Saca de `buf` la siguiente parte que ya se puede decir. La primera sale antes, en la primera pausa.
    `flows`: la voz suena mientras se genera. No gana nada partiendo por las comas, y cada corte se oye: cada trozo lleva su propia entonación."""
    m = next((m for m in re.finditer(r"[.!?…]+[»\")]*(?=\s)|\n+" if flows else r"[.!?…:]+[»\")]*(?=\s)|\n+", buf) if not ABBR.search(buf[:m.end()])), None)
    if flows:
        if (m.end() if m else len(buf)) > 180:      # mientras llega el texto se espera al punto; una frase larguísima sí se parte, pero nunca dejando «señor» o «como mínimo» solos
            c = next((c for c in re.finditer(r"[,;:](?=\s)", buf) if c.end() > 80 and re.match(r"\s[^,;:.!?…]{22}", buf[c.end():])), None)
            m = c if c and (not m or c.end() < m.end()) else m
        return (buf[:m.end()], buf[m.end():]) if m else (None, buf)
    if first and (c := re.search(r"[,;](?=\s)", buf)) and c.end() > 24 and (not m or c.end() < m.end()):
        m = c
    return (buf[:m.end()], buf[m.end():]) if m else (None, buf)


class Turn:
    """Una petición de Albert y su respuesta. Hace de oído de la puerta (door.Hear) mientras el modelo trabaja."""

    def __init__(self, talk, text):
        self.talk, self.text, self.at = talk, text, time.time()
        self.row, self.job, self.shown = None, None, None
        self.out, self.used = [], False      # lo respondido, y si ya ha usado herramientas
        self.back = False                    # sigue por detrás: Albert ha pedido otra cosa
        self.quiet = False                   # sigue, pero sin decirlo: «silencio»
        self.held = None                     # lo que quedaba por decir cuando Albert habló encima
        self.said = ""
        self.mute = False                    # no iba con él: ni contesta ni lo guarda

    @property
    def live(self):
        return bool(self.job) and not self.job.done()

    def say(self, text, gesture=None):
        if self.back or self.quiet:
            return
        if self.held is not None:
            self.held.append((text, gesture))
        else:
            self.talk.say(text, gesture)

    async def asked(self, text, approval):
        if self.back:
            return await self.talk.need(approval)
        self.quiet, self.held = False, None
        self.talk.approval = approval
        self.talk.say(text, "duda")

    async def answered(self):
        if (a := self.talk.approval) and self.row and a["task_id"] == self.row.id:
            self.talk.approval = None
        if not self.back:
            await self.talk.set_state("thinking")

    async def visual(self, data):
        self.shown = data
        if not self.back:
            await self.talk.send("visual", data=data)

    async def stop(self):
        if self.live:
            self.job.cancel()
            await asyncio.gather(self.job, return_exceptions=True)


class Talk:
    eco, mine, sure = None, False, False     # quita el altavoz del micrófono; en la frase que se oye, ¿ha hablado alguien por encima?
    over = False        # lo que se está oyendo empezó mientras JARVIS hablaba

    def __init__(self, sock, device, conversation_id=None, mode="talk", text="", rate=0):
        self.sock, self.device, self.conversation_id = sock, device, conversation_id
        self.mode, self.first = mode, text
        self.rate = rate if 8000 <= rate <= 96000 else 0        # frecuencia de su altavoz; sin ella, las frases van enteras
        self.ear = None
        self.pool = ThreadPoolExecutor(1, "ear")
        self.gen = 0                    # sube al interrumpir: lo sintetizado antes ya no se envía
        self.tts = asyncio.Queue()
        self.sent, self.started = [], 0  # frases enviadas en este turno y cuántas han empezado a sonar
        self.playing, self.count = False, 0
        self.until, self.halt = 0.0, None       # hasta cuándo hay voz ya enviada, y cómo cortar la que se está preparando
        self.turn: Turn | None = None
        self.behind: list[Turn] = []     # peticiones que siguen por detrás
        self.approval = None
        self.notes = []                 # lo que el modelo debe saber y no ha visto
        self.jobs = {}
        self.touched = time.time()
        self.lock = asyncio.Lock()
        self.state = ""
        self.ducked = self.deaf = False
        self.loop = None
        self.times = {}

    def trace(self, turn, **ms):
        """Cuánto tarda cada parte. Si la respuesta tarda demasiado, queda apuntado para la próxima mejora."""
        self.times |= ms
        if "total" in ms:
            if TRACE:
                print("TIEMPOS", {k: round(v, 2) for k, v in self.times.items()}, flush=True)
            if ms["total"] > 3.5:
                improve.friction("respuesta lenta", f"{turn.text[:120]} ({ms['total']:.1f} s)")

    # --- Envío ---

    async def send(self, type_, **data):
        async with self.lock:
            await self.sock.send_json({"type": type_, **data})

    async def set_state(self, s):
        if s != self.state:
            self.state = s
            await self.send("state", value=s)

    @property
    def flows(self):
        return bool(self.rate) and voice.flows()

    def say(self, text, gesture=None):
        """Pone a decir un texto. Lo largo va por partes: la primera suena antes."""
        first, flows = not self.sent and self.tts.empty(), self.flows
        while len(text) > 60 and (p := split(text, first, flows))[0] and p[1].strip():
            self.tts.put_nowait((self.gen, p[0].strip(), gesture))
            text, first, gesture = p[1], False, None
        if voice.plain(text):
            self.tts.put_nowait((self.gen, text.strip(), gesture))

    def fresh(self):
        """Empieza algo nuevo que decir: lo de antes ya no cuenta como oído."""
        self.sent, self.started = [], 0

    async def _speaker(self):
        while True:
            gen, text, gesture = await self.tts.get()
            try:
                if gen == self.gen:
                    while self.ear and self.ear.on and not self.playing and self.ear.text:     # no hablar encima de Albert
                        await asyncio.sleep(0.03)
                    # Dos frases por delante bastan: preparar más gasta procesador justo cuando Albert puede interrumpir.
                    while gen == self.gen and self.playing and len(self.sent) - self.started >= 2:
                        await asyncio.sleep(0.05)
                    if gen != self.gen:
                        continue
                    first, t0, turn = not self.sent, time.time(), self.turn
                    ready, stop = text in voice.CANNED, threading.Event()
                    self.halt = stop
                    # Si queda voz por sonar para rato, esta frase se prepara entera y sale a su volumen exacto; si no, empieza ya.
                    whole = self.playing and self.until - t0 > voice.takes(text) or len(text) < 16       # «Vale.» se prepara en un suspiro
                    it = await asyncio.to_thread(voice.stream, text, self.rate, stop, whole) if self.rate and not ready else None
                    if stop.is_set():
                        if it:
                            await asyncio.to_thread(collections.deque, it, 0)
                        continue
                    wav = None if it else await asyncio.to_thread(voice.canned if ready else voice.speak, text)
                    if gen != self.gen:
                        stop.set()
                        if it:
                            await asyncio.to_thread(collections.deque, it, 0)     # suelta el modelo
                        continue
                    async with self.lock:
                        self.sent.append(text)
                        if first and turn and turn.live:
                            self.trace(turn, voz=time.time() - t0, total=time.time() - turn.at)
                        self.playing, self.count = True, self.count + 1
                        n = self.count
                        await self.sock.send_json({"type": "say", "text": text, "gen": gen, "n": n, "gesture": gesture, **({"rate": self.rate} if it else {})})
                        if wav:
                            self._more(sound.length(wav))
                            await self.sock.send_bytes(wav)
                    if it:
                        await self._pour(it, gen, n, stop)
            except voice.VoiceError as e:
                await self.send("error", text=str(e))
            finally:
                self.tts.task_done()

    def _more(self, seconds):
        self.until = max(self.until, time.time()) + seconds

    async def _pour(self, it, gen, n, stop):
        """Manda la frase según se genera. Si Albert interrumpe, se deja de generar en el acto."""
        end = object()
        try:
            while (c := await asyncio.to_thread(next, it, end)) is not end and gen == self.gen:
                self._more(len(c) / self.rate)
                async with self.lock:
                    await self.sock.send_bytes(sound.pcm(c))
        except Exception as e:  # noqa: BLE001 - se corta a media frase: se oye lo que hay y se sigue con la siguiente
            print(f"Frase cortada: {type(e).__name__}: {str(e)[:200]}", flush=True)
        finally:
            stop.set()
            with contextlib.suppress(Exception):
                await asyncio.to_thread(collections.deque, it, 0)
        await self.send("said", gen=gen, n=n)

    async def _said(self):
        """Espera a que se haya oído todo."""
        await self.tts.join()
        for _ in range(80):
            if not self.playing:
                break
            await asyncio.sleep(0.1)

    async def _free(self):
        """Espera un hueco: ni Albert está hablando ni él diciendo otra cosa."""
        while self.state != "listening" or self.approval or not self.tts.empty() or (self.ear and self.ear.on):
            await asyncio.sleep(0.3)

    # --- Vida de la conversación ---

    async def run(self):
        global current
        if current:
            await current.close("Has abierto la conversación en otro dispositivo.")
        current, self.loop = self, asyncio.get_running_loop()
        voice.occupied(True)
        voice.reading.set()         # si estaba leyendo algo en voz alta, la voz queda libre para conversar
        proc.full_speed(True)
        order = voice.order(self.first) if self.first else None
        if not self.first:
            self.say(voice.pick(voice.READY if self.mode == "talk" else voice.HELLO))
        jobs = [asyncio.create_task(f()) for f in (self._speaker, self._idle, self._watch)]
        try:
            self.ear = await asyncio.get_running_loop().run_in_executor(self.pool, voice.Ear)
            await self.send("mode", value=self.mode)
            if self.first and not order:
                await self.heard(self.first)
            else:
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
                current = None
                voice.occupied(False)
                proc.full_speed(False)
            for j in jobs:
                j.cancel()
            # Lo que está a medias no se pierde por colgar: acaba y queda escrito en la conversación.
            for t in [self.turn, *self.behind]:
                if t and t.live:
                    if t.used or t.back:
                        t.back = True
                        _late.add(t.job)
                        t.job.add_done_callback(_late.discard)
                    else:
                        await t.stop()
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
        cfg = db.get_setting("voice")
        while True:
            await asyncio.sleep(1)
            if self.playing or self.approval or (self.turn and self.turn.live) or (self.ear and self.ear.on):
                self.touched = time.time()
            elif time.time() - self.touched > (cfg["talk"] if self.mode == "talk" else cfg["follow"]):
                await self.close("He cerrado la conversación: llevábamos un rato en silencio." if self.mode == "talk" else "")
                return

    async def need(self, a):
        """Algo que va por detrás necesita permiso: se pregunta cuando haya un hueco."""
        await self._free()
        if any(x["id"] == a["id"] for x in orchestrator.waiting()):
            self.fresh()
            self.approval = a
            self.say("Para seguir con lo otro necesito tu permiso. " + a["reason"], "duda")

    async def _watch(self):
        """Cuenta de palabra los encargos que terminan, sin pisar lo que se esté diciendo."""
        q = events.subscribe(self.device.id)
        try:
            while True:
                e = await q.get()
                d = e["data"]
                if e["type"] == "task" and d["title"] == initiative.MAIL:      # la consulta de la agenda se ve en Inicio: no se cuenta
                    continue
                if e["type"] == "task" and d["status"] in ("running", "planning", "queued"):
                    self.jobs[d["id"]] = True
                elif e["type"] == "approval" and d["status"] == "pending" and work.job(d["task_id"]):
                    await self.need(d)
                elif e["type"] == "notification" and d.get("say"):
                    await self._free()
                    self.fresh()
                    self.touched = time.time()
                    self.notes.append("Acabas de avisarle de una reunión que empieza enseguida" if d["level"] == "meeting" else f"Acabas de decirle por tu cuenta: {d['say']}")
                    self.say(d["say"])
                elif e["type"] == "task" and d["id"] in self.jobs and d["status"] in ("completed", "failed") and work.job(d["id"]):
                    self.jobs.pop(d["id"])
                    await self._free()
                    good = d["status"] == "completed"
                    self.notes.append(f"El encargo «{d['title']}» ha terminado {'bien' if good else 'mal'} y se lo acabas de decir. Resultado: {(d['result'] or '')[:3000]}")
                    self.fresh()
                    self.touched = time.time()
                    self.say(f"Ya está: {d['title']}. ¿Te lo resumo?" if good else f"No ha salido bien lo de {d['title']}. ¿Te cuento por qué?", "exito" if good else "error")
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
                await self.rest()
        elif m.get("type") == "hush":
            await self.silence()
        elif m.get("type") == "mode" and m.get("value") in ("talk", "attention"):
            self.mode = m["value"]
            await self.send("mode", value=self.mode)

    async def rest(self):
        await self.set_state("approval" if self.approval else "thinking" if self.turn and self.turn.live and not self.turn.quiet else "listening")

    # --- Oír ---

    async def _audio(self, raw):
        import numpy as np
        x = np.frombuffer(raw[:voice.CHUNK * 2], np.int16)
        if len(x) != voice.CHUNK or self.deaf:
            return
        if len(raw) == voice.CHUNK * 4:       # la segunda mitad es lo que sonaba por el altavoz
            self.eco = self.eco or Eco(self.device and self.device.id)
            x = self.eco(x, np.frombuffer(raw[voice.CHUNK * 2:], np.int16))
            self.mine = self.mine or self.eco.near
        got = await asyncio.get_running_loop().run_in_executor(self.pool, self.ear.feed, x)
        for kind, text in got:
            said = " ".join(self.sent[-4:])
            if kind == "speech":
                self.over, self.mine, self.sure = self.playing, False, bool(self.eco and self.eco.known >= LEARNT)
            # Una frase que empezó mientras él hablaba puede cerrarse cuando ya ha callado: sigue pudiendo ser su eco.
            # Lo que empieza después es de Albert, aunque repita sus palabras («¿gas o bomba?» «Gas»). A medio oír basta la mitad: llega roto.
            mine = echo(text, said, 0.5 if kind == "partial" else 0.56)
            if self.sure:        # se sabe qué está sonando: manda la fuerza con que llega, no solo las palabras. «Espera» vale aunque él acabe de decir «se espera lluvia»
                near = self.mine if kind == "final" else self.eco.near
                mine = not near or mine and not (HUSH.match(router.norm(text)) or voice.order(text))
            if kind != "speech" and (self.playing or self.over) and mine:
                if kind == "final" and self.ducked:     # era yo mismo por el altavoz: el volumen vuelve a su sitio
                    self.ducked = False
                    await self.send("duck", on=False)
                continue
            # Con la primera palabra que no es eco, bajo un poco la voz; con la segunda, me callo.
            if kind == "partial" and self.playing and not self.ducked and words(text):
                self.ducked = True
                await self.send("duck", on=True)
            if kind == "final" and self.ducked:
                self.ducked = False
                await self.send("duck", on=False)
            if kind == "partial":
                self.touched = time.time()
                await self.send("partial", text=text)
                # Dos palabras propias bastan para callarse; con una sola podría ser un ruido, salvo que sea su nombre o una orden.
                if self.playing and (len(words(text)) >= 2 or HUSH.match(router.norm(text)) or voice.order(text) or voice.called(text)[0] or self.approval and words(text)) and (voice.order(voice.called(text)[1]) or await self._his(self.ear.buf)):
                    await self.hush()
            elif kind == "final" and text:
                if voice.order(voice.called(text)[1]) not in ("deaf", "silence") and not await self._his(self.ear.clip):
                    await self.send("partial", text="No me suena esa voz, así que no contesto.")
                    continue
                await self.heard(text)
            elif kind == "final":
                await self.send("partial", text="")

    async def _his(self, clip):
        """¿Habla Albert? Sin su voz aprendida, siempre que sí."""
        if not clip or not quien.on():
            return True
        import numpy as np
        return await asyncio.to_thread(quien.his, np.concatenate(clip))

    async def hush(self):
        """Se calla al instante. El trabajo sigue; lo que quedaba por decir se guarda hasta saber qué quiere Albert."""
        rest = []
        while not self.tts.empty():
            rest.append(self.tts.get_nowait()[1:])
            self.tts.task_done()
        cut = self.playing or bool(rest)
        if self.turn and cut and self.turn.held is None:
            self.turn.held = [(x, None) for x in self.sent[max(0, self.started - 1):]] + rest
            self.turn.said = " ".join(self.sent[:self.started])
        self.gen += 1
        self.playing, self.until = False, 0.0
        if self.halt:
            self.halt.set()
        await self.send("stop", gen=self.gen)
        return cut

    async def silence(self):
        """«Silencio»: deja de hablar ya. Lo que esté haciendo sigue, y la respuesta queda escrita."""
        await self.hush()
        if self.turn and self.turn.live:
            self.turn.quiet = True
        await self.set_state("listening")

    async def interrupt(self):
        """Se calla y deja lo que estaba haciendo."""
        cut, t = await self.hush(), self.turn
        if t and t.live:
            await t.stop()
        if t and (cut or t.held is not None) and t.said:
            self.notes.append(f"Albert te ha interrumpido. De tu respuesta solo oyó: «{t.said[-300:]}»")
        self.turn = None

    async def off(self):
        """«Deja de escuchar»: el micrófono se cierra antes de despedirse, y no vuelve hasta que Albert lo encienda a mano."""
        if self.deaf:
            return
        self.deaf = True
        await self.send("mic", on=False)
        await asyncio.to_thread(voice.stop_wake)
        await self.interrupt()
        self.fresh()
        self.say(voice.pick(voice.OFF))
        await self.set_state("speaking")
        asyncio.create_task(self._leave())

    async def _leave(self):
        await self._said()
        await self.close()

    async def heard(self, text):
        self.touched = time.time()
        named, rest = voice.called(text)
        if named:
            if not rest:        # solo su nombre
                await self.hush()
                self.fresh()
                await self.set_state("listening")
                return self.say(voice.pick(voice.HELLO))
            text = rest
        t = router.norm(text).strip(" ¿?¡!.,")
        order = voice.order(text)
        cut = self.playing or self.turn and self.turn.held is not None
        if order == "deaf" or cut and CLIPPED.match(t):
            await self.send("user", text=text)
            return await self.off()
        if order == "silence":
            return await self.silence()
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
            if self.turn and self.turn.row and self.approval["task_id"] == self.turn.row.id:
                orchestrator.decide(self.approval["id"], False, f"{self.device.name}, cambió de tema")
            self.approval = None        # el permiso de un trabajo en segundo plano sigue esperando en pantalla
        turn = self.turn if self.turn and self.turn.live else None
        if order == "talk":
            self.mode = "talk"
            await self.hush()
            self.fresh()
            await self.send("mode", value="talk")
            await self.set_state("listening")
            return self.say(voice.pick(voice.READY))
        if ACK.match(t):
            if self.playing and not any("?" in x for x in self.sent[-2:]):        # un «vale» suelto mientras habla, sin que él haya preguntado: ni se calla ni contesta a eso
                return
            if self.turn and self.turn.held:        # «vale, vale»: me acompaña, no me corta. Sigo donde iba
                held, self.turn.held = self.turn.held, None
                self.fresh()
                for x in held:
                    self.say(*x)
                return
            if turn and not self.playing:
                return
        if await self._about(t, turn):
            return
        if HUSH.match(t):
            await self.interrupt()
            return await self.set_state("listening")
        if BYE.match(t) or (re.match(r"(?:vale |venga |bueno )?(?:adios|hasta luego|hasta manana)\b", t) and len(t.split()) < 5):
            await self.hush()
            self.fresh()
            self.say("Hasta luego, Albert.", "saludo")
            return asyncio.create_task(self._leave())
        # Si sigue hablando antes de que yo haya dicho nada, es la misma petición.
        unfinished = turn and not self.started and not turn.used and time.time() - turn.at < 4
        # Otra cosa mientras trabajo: lo primero sigue por detrás. Si lo corrige o solo me corta la palabra, se deja.
        if turn and not unfinished and not FIX.match(t) and (turn.used or not self.sent):
            await self.hush()
            turn.back, turn.held = True, None
            self.behind.append(turn)
        elif turn or self.playing or self.turn and self.turn.held is not None:
            await self.interrupt()
        if unfinished:
            text = f"{turn.text} {text}"
        self.times = {}
        self.fresh()
        self.turn = new = Turn(self, text)
        await self.send("user", text=text)
        await self.set_state("thinking")
        new.job = asyncio.create_task(self._turn(new))

    async def _about(self, t, turn):
        """Preguntas y órdenes sobre lo que tiene entre manos o cómo habla. True si era eso."""
        jobs = orchestrator.working()
        if DOING.match(t):
            mine = [x.text for x in ([turn] if turn else []) + self.behind if x.live]
            if self.playing:
                await self.hush()
            self.fresh()
            what = [f"con lo que me has pedido: «{x[:90].rstrip(' .,')}»" for x in mine[:2]] + [f"{j['title']}" + (f", {j['step'][0].lower() + j['step'][1:]}" if j["step"] else "") for j in jobs[:3]]
            self.say("Ahora mismo, " + "; y además, ".join(what) + "." if what else voice.pick(IDLE))
            if not turn:
                await self.set_state("listening")
            return True
        if DROP.match(t) and (turn or self.behind or len(jobs) == 1):
            gone = turn or next((x for x in reversed(self.behind) if x.live), None)
            if gone:
                await self.interrupt() if gone is turn else await gone.stop()
            else:
                await asyncio.to_thread(crew.stop, jobs[0]["id"])
            self.fresh()
            self.say(voice.pick(DROPPED))
            await self.set_state("listening")
            return True
        if BEHIND.match(t) and turn:
            await self.hush()
            turn.back, turn.held = True, None
            self.behind.append(turn)
            self.turn = None
            self.fresh()
            self.say(voice.pick(BACK))
            await self.set_state("listening")
            return True
        if GO_ON.match(t) and self.turn and self.turn.held:
            held, self.turn.held = self.turn.held, None
            self.fresh()
            for x in held:
                self.say(*x)
            return True
        if (less := LESS.match(t)) or MORE.match(t):
            c = db.get_setting("proactive")
            c["level"] = initiative.LEVELS[max(0, min(3, initiative.rank() + (-1 if less else 1)))]
            db.set_setting("proactive", c)
            from .main import _settings
            events.emit("settings", _settings())
            await self.hush()
            self.fresh()
            self.say({"silencio": "Ni mu. Solo tus recordatorios y lo que necesite tu permiso.", "discreto": "Discreto, entonces. Solo te aviso si algo va mal.", "normal": "Hecho. Te aviso de lo importante y poco más.", "iniciativa": "Con mucho gusto. Luego no digas que no te avisé."}[c["level"]])
            await self.set_state("listening")
            return True
        if m := PACE.match(t):
            cfg, w = dict(db.get_setting("voice")), m[1]
            if w in ("despacio", "lento", "rapido", "deprisa"):
                cfg["speed"] = round(min(1.5, max(.7, cfg["speed"] + (-.1 if w in ("despacio", "lento") else .1))), 2)
            else:
                cfg["volume"] = round(min(1.6, max(.3, cfg.get("volume", 1.0) + (.25 if w in ("alto", "fuerte") else -.25))), 2)
            db.set_setting("voice", cfg)
            from .main import _settings
            events.emit("settings", _settings())
            await self.hush()
            self.fresh()
            self.say(voice.pick(("¿Así mejor?", "¿Mejor así?", "Tomo nota. ¿Así?")))
            await self.set_state("listening")
            return True
        return False

    # --- Responder ---

    async def _turn(self, turn):
        text = turn.text
        t = orchestrator.submit(text, self.conversation_id, "Voz", run=False)
        self.conversation_id = t["conversation_id"]
        turn.row = row = orchestrator._set(t["id"], status="running", started=db.now())
        orchestrator._running[row.id] = asyncio.current_task()
        out, private, ok = turn.out, False, "completed"
        try:
            hit = router.match(text)
            if hit and "reply" in hit:
                out.append(hit["reply"])
                turn.say(hit["reply"])
                self.notes.append(f"Albert: {text} / JARVIS: {hit['reply']}")
            elif hit:
                orchestrator._set(row.id, agent=hit["agent"])
                orchestrator.log(row.id, "Lo resuelvo aquí, sin gastar tu plan.", hit["agent"])
                turn.used = True
                r = await orchestrator.local(row, Free(), hit, turn)
                private = bool(r and r.get("private"))
                said = r["text"] if r else "De acuerdo, no lo hago."
                if r and r.get("visual"):
                    await turn.visual(r["visual"])
                out.append(said)
                turn.say(said if len(said) < 400 else said[:400].rsplit(" ", 1)[0] + "… El resto lo tienes en pantalla.")
                if not private or db.get_setting("cloud_private"):
                    self.notes.append(f"Albert: {text} / JARVIS: {said[:600]}")
            else:
                slow = asyncio.create_task(self._slow(turn))
                try:
                    await self._ask(turn)
                finally:
                    slow.cancel()
        except (ToolError, ProviderError) as e:
            ok = "failed"
            out.append(str(e))
            turn.say(str(e), "error")
        except asyncio.CancelledError:
            ok = "cancelled"
        except Exception as e:  # noqa: BLE001 - la conversación tiene que seguir
            ok = "failed"
            orchestrator.log(row.id, f"{type(e).__name__}: {e}")
            out.append("Algo ha fallado dentro de JARVIS. ¿Lo repites?")
            turn.say(out[-1], "error")
        finally:
            orchestrator._running.pop(row.id, None)
            orchestrator._expire(row.id)
            if self.approval and self.approval["task_id"] == row.id:
                self.approval = None
        full = " ".join(x.strip() for x in out).strip()
        if turn.mute:
            await asyncio.to_thread(orchestrator.unheard, row.id)
            await self.send("user", text="")
            if self.turn is turn:
                await self.set_state("listening")
            return
        self._save(turn, ok, full, private)
        if ok == "cancelled":
            return
        if turn.back:
            return await self._tell(turn, ok, full)
        await self.tts.join()
        if not self.playing and self.turn is turn:
            await self.rest() if self.approval else await self.set_state("listening")

    async def _tell(self, turn, ok, full):
        """Ha acabado lo que seguía por detrás: se cuenta cuando haya un hueco, si la conversación sigue abierta."""
        if turn in self.behind:
            self.behind.remove(turn)
        if current is not self or turn.quiet or not full:
            return
        self.notes.append(f"Ya le has contado lo que quedaba pendiente de «{turn.text[:200]}»: {full[:600]}")
        await self._free()
        self.fresh()
        self.touched = time.time()
        self.say(f"Sobre lo de antes. {full if len(full) < 450 else full[:450].rsplit('. ', 1)[0] + '. El resto lo tienes en pantalla.'}", "exito" if ok == "completed" else "error")

    async def _slow(self, turn):
        """Si la respuesta tarda, una muletilla: el silencio parece que no ha oído."""
        await asyncio.sleep(2.4)        # casi todas las respuestas llegan antes: con 2 s se pisaba con ellas, y con 3 el silencio ya se hace largo
        if turn is self.turn and not self.sent and self.tts.empty():
            turn.say(voice.pick(voice.THINK))

    def _save(self, turn, ok, text, private):
        if not orchestrator.exists(turn.row.id):     # la conversación se ha borrado mientras hablábamos
            return
        if ok == "cancelled":
            text = turn.said + " …" if turn.said else ""
        orchestrator.finish_voice(turn.row, ok, text, turn.shown, private)

    async def _ask(self, turn):
        for again in (True, False):
            try:
                return await self._think(turn)
            except ProviderError as e:
                orchestrator.log(turn.row.id, f"Modelo no disponible: {e}")
                if e.kind in SWITCH and again and not turn.out and (await mind.providers.pick())[1]["ready"]:
                    continue        # el otro modelo coge el relevo con la misma conversación
                raise ProviderError(f"{e} Mientras tanto puedo abrirte programas, ver cómo va el PC y llevar tus tareas y recordatorios.", e.kind) from e

    async def _think(self, turn):
        row, out, buf, first, feel = turn.row, turn.out, "", True, None
        notes, self.notes = self.notes, []
        async with mind.on(self.conversation_id, self.behind[-1].text if self.behind else "") as head:
            head.notes += notes
            async for kind, v in head.think(row.id, turn.text, turn, spoken=True):
                if kind == "text":
                    if "pensar" not in self.times:
                        self.trace(turn, pensar=time.time() - turn.at)
                    out.append(v) if not out else out.__setitem__(-1, out[-1] + v)
                    buf += v
                    while True:
                        part, buf = split(buf, first, self.flows)
                        if not part:
                            break
                        turn.say(part, feel)
                        first, feel = False, None
                elif kind == "gesture" and v == "nada":     # no iba con él: ni una palabra, y no queda escrito
                    turn.mute, buf = True, ""
                    out.clear()
                    break
                elif kind == "gesture":        # va con la frase que empieza ahí
                    if buf.strip():
                        turn.say(buf, feel)
                        buf, first = "", False
                    feel = v
                elif kind == "tool":        # antes de esperar, se dice lo que ya haya
                    if first and not buf.strip() and not self.sent and self.tts.empty() and not v.endswith("mostrar"):       # dibujar es un momento
                        buf = voice.pick(voice.THINK)
                    turn.say(buf, feel)
                    buf, first, feel, turn.used = "", True, None, True
                    out.append("")
                    if name := mind.label(v):
                        orchestrator.log(row.id, name)
                        if not turn.back:
                            await self.send("doing", text=name)
            orchestrator._set(row.id, execution=head.maker.execution)
            if (main := mind.minds.get(self.conversation_id)) and main is not head:      # ha contestado otra en paralelo: la principal tiene que saberlo
                main.notes.append(f"Mientras trabajabas, Albert: {turn.text[:300]} / JARVIS: {' '.join(out).strip()[:600]}")
        turn.say(buf, feel)
