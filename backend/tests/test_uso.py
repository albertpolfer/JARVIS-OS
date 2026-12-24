"""Uso de Claude: se cuenta cada respuesta una vez, también las de los ayudantes y las interrumpidas."""
import asyncio

from jarvis import db, usage
from jarvis.providers import claude


class Pipe:
    returncode, pid = None, 0
    stdin = type("In", (), {"write": lambda *_: None, "drain": lambda *_: asyncio.sleep(0)})()


def ev(kind, id_=None, parent=None, **u):
    e = {"type": kind, "message": {"id": id_, "usage": u}} if kind == "message_start" else {"type": kind, "usage": u}
    return {"type": "stream_event", "event": e, "parent_tool_use_id": parent}


def turn(events, keep=False):
    async def go():
        live = claude.Live("", "", keep=keep)
        live.p, live.q = Pipe(), asyncio.Queue()

        async def start():
            return None
        live.start = start
        for e in events:
            live.q.put_nowait(e)
        async for _ in live.ask("hola"):
            pass
    asyncio.run(go())


def test_counts_each_answer_once():
    with db.session() as s:
        s.query(db.Usage).delete()
    turn([ev("message_start", "a", input_tokens=10, cache_read_input_tokens=5000, output_tokens=1),
          {"type": "assistant", "message": {"id": "a", "usage": {"input_tokens": 10, "output_tokens": 1}, "content": []}},
          ev("message_delta", output_tokens=40),
          ev("message_start", "b", input_tokens=20, output_tokens=1), ev("message_delta", output_tokens=7), {"type": "result"}])
    turn([ev("message_start", "c", input_tokens=100, output_tokens=1), ev("message_delta", output_tokens=50),
          {"type": "assistant", "parent_tool_use_id": "t1", "message": {"id": "d", "usage": {"input_tokens": 30, "output_tokens": 3}, "content": []}}, {"type": "result"}], keep=True)
    d = usage.days()[-1]
    assert (d["charla"], d["trabajo"], d["turns"], d["cached"]) == (10 + 40 + 20 + 7, 100 + 50 + 33, 2, 5000)
    assert len(usage.days()) == 14 and not usage.days()[0]["turns"]


def test_usage_endpoint(api):
    assert len(api.get("/api/usage").json()) == 14
