import asyncio
import threading
from types import SimpleNamespace
from collections import deque


def make_stub():
    class Stub:
        def __init__(self):
            self._mic_ring = deque(maxlen=24)
            self._mic_ring_lock = threading.Lock()
            self._loop = asyncio.new_event_loop()
            self._mic_ready_event = asyncio.Event()

        def _pop_mic_chunk(self):
            with self._mic_ring_lock:
                if not self._mic_ring:
                    self._mic_ready_event.clear()
                    return None
                data = self._mic_ring.popleft()
                if not self._mic_ring:
                    self._mic_ready_event.clear()
                return data

        def _enqueue_mic_chunk(self, data: bytes) -> None:
            if not data:
                return
            block = bytes(data)
            with self._mic_ring_lock:
                was_empty = not self._mic_ring
                self._mic_ring.append(block)
            if was_empty and self._loop is not None:
                self._loop.call_soon_threadsafe(self._mic_ready_event.set)

    return Stub()


def test_ring_bounded_and_fifo():
    s = make_stub()
    for i in range(30):
        s._enqueue_mic_chunk(bytes([i]))
    assert len(s._mic_ring) == 24
    got = [s._pop_mic_chunk()[0] for _ in range(24)]
    assert got == list(range(6, 30))


def test_empty_event_is_cleared():
    s = make_stub()
    s._enqueue_mic_chunk(b'a')
    s._loop.run_until_complete(asyncio.sleep(0))
    assert s._mic_ready_event.is_set()
    assert s._pop_mic_chunk() == b'a'
    assert not s._mic_ready_event.is_set()
    s._loop.close()
