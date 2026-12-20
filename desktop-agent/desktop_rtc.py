"""Windows video sender. Only screen pixels travel over WebRTC. Inputs use Palverse's authenticated job queue."""
import asyncio
import concurrent.futures
import fractions
import threading
import time

import av
from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection, RTCSessionDescription, VideoStreamTrack
from aiortc.mediastreams import MediaStreamError
from mss import MSS

# Max width, height and capture frequency. WebRTC separately adapts encoder bitrate to receiver feedback.
LEVELS = [(640, 360, 10), (960, 540, 12), (1280, 720, 15), (1600, 900, 20)]
_active = threading.Lock()


def scaled(width, height, limit):
    scale = min(1, limit[0] / width, limit[1] / height)
    return max(2, int(width * scale) & ~1), max(2, int(height * scale) & ~1)


def pixels(shot, mouse=None):
    frame = av.VideoFrame(shot.width, shot.height, 'bgra')
    plane = frame.planes[0]
    stride = shot.width * 4
    data = shot.raw
    if mouse:
        x, y = mouse
        if 0 <= x < shot.width and 0 <= y < shot.height:
            # Windows GDI omits the pointer. Add a small two-tone cross at its physical coordinates.
            for i in range(-9, 10):
                for dx, dy in ((i, 0), (0, i)):
                    if 0 <= x+dx < shot.width and 0 <= y+dy < shot.height:
                        pos = (y+dy)*stride + (x+dx)*4
                        data[pos:pos+4] = b'\xff\xff\xff\xff' if abs(i) < 7 else b'\0\0\0\xff'
    if plane.line_size == stride:
        plane.update(data)
    else:
        source, dest = memoryview(data), memoryview(plane)
        for y in range(shot.height):
            offset = y * plane.line_size
            dest[offset:offset+stride] = source[y*stride:(y+1)*stride]
    return frame


def jpeg(width, height):
    """Fast first image and relay fallback. No process launch or temporary screenshot."""
    with MSS() as capture:
        frame = pixels(capture.grab((0, 0, width, height)))
    encoder = av.CodecContext.create('mjpeg', 'w')
    encoder.width, encoder.height = scaled(width, height, LEVELS[-1])
    encoder.pix_fmt = 'yuvj420p'
    encoder.time_base = fractions.Fraction(1, 15)
    encoder.qmin = encoder.qmax = 6
    frame = frame.reformat(encoder.width, encoder.height, format=encoder.pix_fmt)
    return bytes(encoder.encode(frame)[0])


class Screen(VideoStreamTrack):
    def __init__(self, size, authorized, check, mouse, source=MSS):
        super().__init__()
        self.size, self.authorized, self.check, self.mouse = size, authorized, check, mouse
        self.source, self.capture = source, None
        self.level, self.healthy = 2, 0
        self.began = self.last = self.stats_at = time.monotonic()
        self.expires = 0
        self.frames = 0
        self.failed = False

    def adapt(self, loss, rtt, fps):
        if loss > .05 or rtt > .45 or fps < LEVELS[self.level][2] * .65:
            self.level, self.healthy = max(0, self.level - 1), 0
        elif loss < .01 and rtt < .22 and fps >= LEVELS[self.level][2] * .85:
            self.healthy += 1
            if self.healthy >= 3:
                self.level, self.healthy = min(len(LEVELS)-1, self.level+1), 0
        else:
            self.healthy = 0

    async def recv(self):
        limit = LEVELS[self.level]
        await asyncio.sleep(max(0, self.last + 1/limit[2] - time.monotonic()))
        self.last = time.monotonic()
        try:
            if self.last >= self.expires or not self.authorized():
                raise MediaStreamError
            if self.check() != self.size:
                raise MediaStreamError  # renegotiate through a fresh screenshot before accepting new coordinates
            if self.capture is None:
                self.capture = self.source()
            image = self.capture.grab((0, 0, *self.size))
            frame = pixels(image, self.mouse()).reformat(*scaled(*self.size, limit), format='yuv420p')
            frame.pts = round((self.last-self.began)*90000)
            frame.time_base = fractions.Fraction(1, 90000)
            self.frames += 1
            return frame
        except Exception as exc:
            self.failed = True
            raise MediaStreamError from exc

    def stop(self):
        if self.capture is not None:
            self.capture.close()
            self.capture = None
        super().stop()


async def session(args, track, lease, answer, cancelled):
    servers = [RTCIceServer(urls=args['stun'])] if args.get('stun') else []
    pc = RTCPeerConnection(RTCConfiguration(iceServers=servers))
    try:
        offer = args['sdp']
        if offer.count('m=') != 1 or 'm=video ' not in offer or 'a=recvonly' not in offer:
            raise ValueError('Expected a receive-only video offer.')
        await pc.setRemoteDescription(RTCSessionDescription(sdp=offer, type='offer'))
        sender = pc.addTrack(track)
        await pc.setLocalDescription(await pc.createAnswer())
        if cancelled.is_set() or answer.cancelled() or not track.authorized():
            return
        if not await asyncio.to_thread(lease) or cancelled.is_set() or not track.authorized():
            return
        track.expires = time.monotonic() + 3.5
        answer.set_result({'sdp': pc.localDescription.sdp})
        deadline = time.monotonic()+12
        while not cancelled.is_set() and not track.failed and pc.connectionState not in ('closed','failed'):
            if pc.connectionState != 'connected' and time.monotonic() > deadline:
                break
            await asyncio.sleep(1)
            now = time.monotonic()
            if not track.authorized() or not await asyncio.to_thread(lease):
                break
            track.expires = now + 3.5
            if now-track.stats_at >= 2 and track.frames:
                stats = await sender.getStats()
                report = next((v for v in stats.values() if v.type == 'remote-inbound-rtp'), None)
                if report:
                    track.adapt(report.fractionLost, report.roundTripTime or 0, track.frames/(now-track.stats_at))
                track.stats_at, track.frames = now, 0
    finally:
        track.stop()
        await pc.close()


def start(args, authorized, check, mouse, lease):
    if not _active.acquire(blocking=False):
        return {}
    answer = concurrent.futures.Future()
    cancelled = threading.Event()

    def run():
        try:
            screen = Screen((args['width'], args['height']), authorized, check, mouse)
            asyncio.run(session(args, screen, lease, answer, cancelled))
        except Exception as exc:
            print('Desktop video unavailable:', type(exc).__name__, flush=True)
        finally:
            if not answer.done():
                answer.set_result({})
            _active.release()

    threading.Thread(target=run, daemon=True, name='Palverse desktop video').start()
    try:
        return answer.result(timeout=9)
    except concurrent.futures.TimeoutError:
        cancelled.set()
        return {}
