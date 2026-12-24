"""Contrato de los proveedores de razonamiento y elección del que toca. La personalidad, la memoria y los permisos no están aquí: valen para cualquiera."""
import asyncio
import contextlib
from typing import AsyncIterator, Protocol


class ProviderError(Exception):
    """El proveedor no puede responder; `kind` distingue límite, sesión, tiempo y otros."""
    def __init__(self, message, kind="error"):
        super().__init__(message)
        self.kind = kind


class Live(Protocol):
    """Una conversación abierta con un modelo."""
    used: float
    session: str | None

    def __init__(self, system: str, token: str, *, cwd=None, model=None, effort="low", append=False, keep=False, resume=None): ...
    async def start(self) -> None: ...
    def ask(self, text: str) -> AsyncIterator[tuple]:
        """Genera ('text', trozo), ('tool', nombre, None | datos) y ('links', direcciones)."""
    async def close(self) -> None: ...


class Provider(Protocol):
    name: str
    execution: str      # "local" o "cloud"
    Live: type[Live]

    async def status(self, refresh: bool = False) -> dict: ...


SWITCH = ("limited", "login", "missing", "off", "api")      # motivos por los que se prueba con el otro


async def pick():
    """(proveedor, estado). «auto»: Claude y, si no puede, el modelo de este PC."""
    from .. import db
    from . import claude, local
    want = db.get_setting("brain")
    first = local if want == "local" else claude
    st = await first.status()
    if not st["ready"] and want == "auto" and (other := await local.status())["ready"]:
        return local, other
    return first, st


async def status():
    p, st = await pick()
    return {**st, "brain": "local" if p.execution == "local" else "claude"}


_going: set = set()


async def glance(wait=2.5):
    """Lo mismo para pintar la pantalla, que no puede esperar a que Claude Code arranque: si tarda, lo dice, y `watch` avisará."""
    t = asyncio.create_task(status())
    _going.add(t)
    t.add_done_callback(_going.discard)
    done, _ = await asyncio.wait({t}, timeout=wait)
    return t.result() if done else {"ready": False, "state": "starting", "text": "Claude Code está arrancando.", "brain": "claude"}


async def watch(tell):
    """Avisa a las ventanas cuando cambia. Antes se quedaban con lo que hubiera al abrirse, aunque ya estuviera arreglado."""
    last = None
    while True:
        st = None
        with contextlib.suppress(Exception):
            st = await status()
            if st != last:
                last = st
                tell(st)
        await asyncio.sleep(30 if st and st["ready"] else 10)
