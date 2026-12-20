"""Small control messages and one overwrite-only shared preview per isolated task."""
from __future__ import annotations

import ctypes
from dataclasses import dataclass
import json
import multiprocessing as mp
import os
import struct
from threading import Thread
from time import monotonic, sleep

from .formats import MAX_BYTES, MAX_SIDE
from .settings import Settings

# Keep Qt and CV imports out of the spawn path.
MAX_META = 32 * 1024
PATCH = 88 * 88
HEADER = struct.Struct("<HHIH")


@dataclass(frozen=True, slots=True)
class Request:
    kind: str
    settings: Settings
    path: str = ""
    start_ms: int = 0
    paused: bool = False
    speed: float = 1.0

    def __post_init__(self):
        if self.kind not in {"live", "analyze", "preview", "verify"}:
            raise ValueError("Tác vụ không hợp lệ.")
        if (self.kind in {"live", "verify"}) == bool(self.path):
            raise ValueError("Nguồn hình ảnh không phù hợp.")
        if self.speed not in (0.25, 0.5, 1.0, 1.5, 2.0, 3.0) or not 0 <= self.start_ms <= 2_147_483_647:
            raise ValueError("Tốc độ hoặc vị trí không hợp lệ.")


class Control:
    """Single-writer flags. A crashed worker cannot leave the parent waiting on a mutex."""

    def __init__(self, context, request: Request):
        self.abort = context.RawValue("b", 0)
        self.finish = context.RawValue("b", 0)
        self.paused = context.RawValue("b", int(request.paused))
        self.speed = context.RawValue("d", request.speed)
        self.seek_ms = context.RawValue("i", request.start_ms)
        self.revision = context.RawValue("I", 0)
        self.boundary = context.RawValue("I", 0)
        self.camera = context.RawValue("b", 0)

    def seek(self, value: int):
        self.seek_ms.value = min(2_147_483_647, max(0, int(value)))
        self.revision.value += 1


@dataclass(slots=True)
class Preview:
    width: int
    height: int
    rgb: bytes
    crop: bytes
    info: dict


class Latest:
    """Consumer makes a private copy under a try-lock. Slow painting never queues frames."""

    def __init__(self, context):
        self._lock = context.Lock()
        self._data = context.RawArray(ctypes.c_ubyte, HEADER.size + MAX_META + PATCH + MAX_BYTES)
        self._version = context.RawValue("Q", 0)
        self._read = 0

    def publish(self, rgb, patch, info: dict):
        metadata = json.dumps(info, ensure_ascii=False, allow_nan=False,
                              separators=(",", ":")).encode("utf-8")
        h, w = rgb.shape[:2]
        size = 0 if patch is None else patch.nbytes
        if (rgb.shape != (h, w, 3) or rgb.nbytes != h * w * 3 or rgb.dtype.name != "uint8"
                or min(w, h) < 1 or max(w, h) > MAX_SIDE
                or not rgb.flags.c_contiguous or len(metadata) > MAX_META
                or (patch is not None and (size != PATCH or not patch.flags.c_contiguous
                                           or patch.shape != (88, 88) or patch.dtype.name != "uint8"))):
            raise ValueError("Khung xem trước không hợp lệ.")
        if not self._lock.acquire(False):
            return False
        try:
            buf = memoryview(self._data).cast("B")
            HEADER.pack_into(buf, 0, w, h, len(metadata), size)
            i = HEADER.size
            buf[i:i + len(metadata)] = metadata
            i += len(metadata)
            if size:
                buf[i:i + size] = memoryview(patch).cast("B")
                i += size
            buf[i:i + rgb.nbytes] = memoryview(rgb).cast("B")
            self._version.value += 1
            return True
        finally:
            self._lock.release()

    def read(self) -> Preview | None:
        if self._read == self._version.value or not self._lock.acquire(False):
            return None
        try:
            buf = memoryview(self._data).cast("B")
            w, h, meta, size = HEADER.unpack_from(buf)
            if (not 1 <= w <= MAX_SIDE or not 1 <= h <= MAX_SIDE
                    or meta > MAX_META or size not in (0, PATCH)):
                raise ValueError("Gói xem trước bị lỗi.")
            i = HEADER.size
            data = bytes(buf[i:i + meta])
            i += meta
            crop = bytes(buf[i:i + size])
            i += size
            rgb = bytes(buf[i:i + w * h * 3])
            self._read = self._version.value
        finally:
            self._lock.release()
        return Preview(w, h, rgb, crop, json.loads(data))


class Mailbox:
    """Bounded control records, separate from lossy previews. No named pipe or network socket."""
    SLOTS = 16
    LIMIT = 131072

    def __init__(self, context, ctrl: Control):
        self.ctrl = ctrl
        self._lock = context.Lock()
        self._bytes = context.RawArray("B", self.LIMIT * self.SLOTS)
        self._lengths = context.RawArray("I", self.SLOTS)
        self._head = context.RawValue("I", 0)
        self._count = context.RawValue("I", 0)

    def send_bytes(self, data: bytes):
        if not 0 < len(data) <= self.LIMIT:
            raise ValueError("Sự kiện quá lớn.")
        while True:
            with self._lock:
                if self._count.value < self.SLOTS:
                    index = (self._head.value + self._count.value) % self.SLOTS
                    dest = memoryview(self._bytes).cast("B")
                    offset = index * self.LIMIT
                    dest[offset:offset + len(data)] = data
                    self._lengths[index] = len(data)
                    self._count.value += 1
                    return
            if self.ctrl.abort.value:
                return
            sleep(0.01)

    def drain(self) -> list[dict]:
        if not self._count.value or not self._lock.acquire(False):
            return []
        records = []
        try:
            src = memoryview(self._bytes).cast("B")
            while self._count.value:
                i = self._head.value
                offset = i * self.LIMIT
                records.append(bytes(src[offset:offset + self._lengths[i]]))
                self._head.value = (i + 1) % self.SLOTS
                self._count.value -= 1
        finally:
            self._lock.release()
        return [json.loads(record) for record in records]


def _watch_parent(parent, control: Control):
    # A normal shutdown closes workers before the UI exits. On an abrupt parent
    # exit the worker must not continue to hold a camera or process frames.
    parent.join()
    control.abort.value = 1
    sleep(1)
    # A blocked native read may never return to the Python cancellation check.
    os._exit(1)


def _entry(request: Request, control: Control, frames: Latest, output: Mailbox):
    try:
        parent = mp.parent_process()
        if parent is not None:
            if not parent.is_alive():
                return
            Thread(target=_watch_parent, args=(parent, control), daemon=True, name="ParentWatch").start()
        from scripts.bootstrap import cache_bytecode
        cache_bytecode()
        if request.kind == "verify":
            from .recognition import adapter_for
            from .registry import Catalogue
            cfg = request.settings
            adapter = adapter_for(Catalogue().require(cfg.model, cfg.language), cfg.backend,
                                  decoder=cfg.decoder, short_phrases=cfg.short_phrases)
            try:
                adapter.load()
                result = {"type": "verified", "backend": adapter.backend, "notice": adapter.notice}
                output.send_bytes(json.dumps(result).encode())
            finally:
                adapter.release()
            output.send_bytes(b'{"type":"done"}')
            return
        from .engine import process
        process(request, control, frames, output)
    except Exception as exc:
        error = {"type": "error", "message": f"{type(exc).__name__} · {str(exc)[:600]}"}
        try:
            output.send_bytes(json.dumps(error).encode())
        except (BrokenPipeError, OSError):
            pass


class Task:
    """Never wait on inference from the event loop. Poll in a Qt timer or a test."""

    def __init__(self, request: Request):
        context = mp.get_context("spawn")
        self.request = request
        self.control = Control(context, request)
        self.frames = Latest(context)
        self.mailbox = Mailbox(context, self.control)
        self.process = context.Process(target=_entry, args=(request, self.control, self.frames, self.mailbox),
                                       name="LipvisionWorker", daemon=True)
        self.closed = self.done = self.failed = False
        self.deadline = None
        self.forced = False
        self.process.start()

    def stop(self, graceful: bool = False):
        if self.closed:
            return
        if graceful and not self.control.abort.value:
            self.control.finish.value = 1
            deadline = monotonic() + 15
        else:
            self.control.abort.value = 1
            deadline = monotonic() + (0.1 if self.deadline is not None else 1.5)
        self.deadline = min(deadline, self.deadline) if self.deadline else deadline

    def poll(self) -> list[dict]:
        if self.closed:
            return []
        alive = self.process.is_alive()
        messages = self.mailbox.drain()
        for msg in messages:
            self.done |= msg["type"] == "done"
            self.failed |= msg["type"] == "error"
        if alive:
            if self.deadline is not None and monotonic() > self.deadline:
                self.process.terminate()
                self.forced = True
                self.deadline = monotonic() + 0.5
        else:
            code = self.process.exitcode
            if not self.done and not self.failed and not self.control.abort.value:
                self.failed = True
                messages.append({"type": "error", "message":
                                 f"Tiến trình xử lý đã dừng (mã {code}). Có thể thử lại bằng CPU."})
            self._release()
        return messages

    def _release(self):
        self.process.join(0)
        self.process.close()
        self.control.camera.value = 0
        self.closed = True

    def close(self):
        if not self.closed:
            self.stop()
            self.process.join(0.4)
            if self.process.is_alive():
                self.process.terminate()
                self.process.join(1)
            if self.process.is_alive():
                self.process.kill()
                self.process.join(1)
            if not self.process.is_alive():
                self._release()
