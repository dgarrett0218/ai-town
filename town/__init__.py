import socket, sys, asyncio
socket.setdefaulttimeout(40)
sys.stdout.reconfigure(line_buffering=True)
from . import video as _v, llm as _l
_t = _v._tts
async def _tts2(*a, **k): return await asyncio.wait_for(_t(*a, **k), 90)
_v._tts = _tts2
_ask = _l.Brain.ask
def _ask2(self, *a, **k): print("AI call", self.calls + 1, flush=True); return _ask(self, *a, **k)
_l.Brain.ask = _ask2
