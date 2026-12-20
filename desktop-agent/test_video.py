"""Synthetic desktop only. The browser test sends an SDP offer on stdin."""
import asyncio
import json
import sys
import time
import types
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))
import desktop_rtc as rtc
from aioice import ice

# No real screen or external ICE services.
ice.get_host_addresses = lambda **kw: ['127.0.0.1']


class Synthetic:
    def __enter__(self): return self
    def __exit__(self, *args): self.close()

    def grab(self, region):
        _, _, width, height = region
        return types.SimpleNamespace(width=width, height=height, raw=bytearray([22, 30, 230, 255]) * (width * height))

    def close(self):
        pass


assert rtc.scaled(3840, 2160, rtc.LEVELS[2]) == (1280, 720)
assert rtc.pixels(Synthetic().grab((0, 0, 481, 320))).width == 481
track = rtc.Screen((640, 360), lambda: True, lambda: (640, 360), lambda: (15, 15), Synthetic)
track.adapt(.2, 0, 15)
assert track.level == 1
for _ in range(3): track.adapt(.001, .03, 12)
assert track.level == 2
track.stop()
rtc.MSS = Synthetic
assert rtc.jpeg(801, 603).startswith(b'\xff\xd8')

async def test_revocation():
    permitted = True
    video = rtc.Screen((640, 360), lambda: permitted, lambda: (640, 360), lambda: (0,0), Synthetic)
    video.expires = time.monotonic() + 3
    frame = await video.recv()
    assert (frame.width, frame.height) == (640, 360)
    permitted = False
    try:
        await video.recv()
        raise AssertionError('Should have stopped capturing')
    except rtc.MediaStreamError:
        assert video.failed
    finally:
        video.stop()


asyncio.run(test_revocation())
if '--serve' in sys.argv:
    offer = json.loads(input())
    def screen(*args):
        return original(*args, source=Synthetic)
    original, rtc.Screen = rtc.Screen, screen
    ans = rtc.start(dict(sdp=offer, width=1600, height=900), lambda: True,
                    lambda: (1600, 900), lambda: (10, 10), lambda: True)
    print(json.dumps(ans), flush=True)
    if not ans: raise SystemExit(1)
    if not rtc._active.acquire(timeout=20): raise SystemExit('video failed to stop')
