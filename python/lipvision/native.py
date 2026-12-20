"""ctypes bridge. The C++ producer and consumer calls release the GIL."""
from __future__ import annotations

import ctypes as c
from dataclasses import dataclass
from functools import lru_cache
import math
import os
import weakref

import numpy as np


class _Frame(c.Structure):
    _fields_ = [("width", c.c_int32), ("height", c.c_int32),
                ("media_ms", c.c_double), ("acquired_s", c.c_double)]


class _Motion(c.Structure):
    _fields_ = [(key, c.c_double) for key in
                ("width", "opening", "ratio", "velocity", "acceleration", "jitter", "roll")]


@dataclass(frozen=True, slots=True)
class Motion:
    width: float
    opening: float
    ratio: float
    velocity: float | None
    acceleration: float | None
    jitter: float | None
    roll: float


@dataclass(slots=True)
class Frame:
    rgb: np.ndarray
    media_ms: float
    acquired_s: float


@lru_cache(maxsize=1)
def core() -> c.CDLL:
    lib = c.CDLL(os.environ["LIPVISION_NATIVE"])
    ptr, num = c.c_void_p, c.c_int
    frame = c.POINTER(_Frame)
    signatures = {
        "lv_abi": (num,), "lv_threads": (num,), "lv_simd": (c.c_uint,),
        "lv_cameras": (num, c.POINTER(c.c_wchar), num, num),
        "lv_queue_create": (ptr, num, num), "lv_queue_free": (None, ptr),
        "lv_queue_close": (None, ptr), "lv_push": (num, ptr, ptr, num, frame, num),
        "lv_pop": (num, ptr, ptr, num, frame), "lv_queue_stats": (num, ptr, c.POINTER(c.c_uint64)),
        "lv_motion_create": (ptr,), "lv_motion_reset": (None, ptr), "lv_motion_free": (None, ptr),
        "lv_measure": (num, ptr, ptr, c.c_double, c.POINTER(_Motion)),
        "lv_crop": (num, ptr, num, num, ptr, ptr, c.POINTER(c.c_double)),
        "lv_normalize": (num, ptr, num, ptr),
    }
    for name, (result, *args) in signatures.items():
        function = getattr(lib, name)
        function.argtypes = args
        function.restype = result
    if lib.lv_abi() != 1:
        raise RuntimeError("Phiên bản ABI của lõi C++ không tương thích.")
    return lib


def cameras() -> list[str]:
    """Only enumerate friendly names. No device activation or microphone API."""
    buf = c.create_unicode_buffer(32 * 256)
    n = core().lv_cameras(buf, 32, 256)
    return [buf[i * 256:(i + 1) * 256].split("\0", 1)[0] or f"Camera {i}" for i in range(n)]


def rgb_input(rgb: np.ndarray) -> np.ndarray:
    if (rgb.ndim != 3 or rgb.dtype != np.uint8 or rgb.shape[2] != 3
            or min(rgb.shape[:2]) < 2 or max(rgb.shape[:2]) > 8192):
        raise ValueError("Cần ảnh RGB uint8 H×W×3 hợp lệ.")
    return np.ascontiguousarray(rgb)


class FrameQueue:
    """SPSC data path with a reusable receive buffer. Pop views expire on the next pop."""

    def __init__(self, slots: int, max_bytes: int):
        if not (1 <= slots <= 32 and max_bytes >= 3 and slots * max_bytes <= 128 * 1024**2):
            raise ValueError("Kích thước hàng đợi ngoài giới hạn.")
        self._ptr = core().lv_queue_create(slots, max_bytes)
        if not self._ptr:
            raise MemoryError("Không thể cấp phát bộ đệm khung hình.")
        self._release = weakref.finalize(self, core().lv_queue_free, self._ptr)
        self._buffer = np.empty(max_bytes, np.uint8)

    def close(self) -> None:
        core().lv_queue_close(self._ptr)

    def push(self, frame: Frame, drop: bool = False) -> bool:
        rgb = rgb_input(frame.rgb)
        meta = _Frame(rgb.shape[1], rgb.shape[0], frame.media_ms, frame.acquired_s)
        code = core().lv_push(self._ptr, rgb.ctypes.data, rgb.nbytes, c.byref(meta), int(drop))
        if code == -1:
            raise EOFError
        if code < 0:
            raise ValueError("Không thể ghi khung hình vào bộ đệm C++.")
        return code > 0

    def pop(self) -> Frame | None:
        meta = _Frame()
        code = core().lv_pop(self._ptr, self._buffer.ctypes.data, self._buffer.nbytes, c.byref(meta))
        if code == -1:
            raise EOFError
        if code == 0:
            return None
        if code != 1:
            raise RuntimeError("Lỗi đọc bộ đệm C++.")
        view = self._buffer[:meta.width * meta.height * 3].reshape(meta.height, meta.width, 3)
        return Frame(view, meta.media_ms, meta.acquired_s)

    @property
    def stats(self) -> tuple[int, int]:
        dropped = c.c_uint64()
        size = core().lv_queue_stats(self._ptr, c.byref(dropped))
        return size, dropped.value


class MotionTracker:
    def __init__(self):
        self._ptr = core().lv_motion_create()
        if not self._ptr:
            raise MemoryError("Không thể tạo bộ theo dõi chuyển động.")
        self._release = weakref.finalize(self, core().lv_motion_free, self._ptr)

    def reset(self) -> None:
        core().lv_motion_reset(self._ptr)

    def measure(self, xy: np.ndarray, time_ms: float) -> Motion:
        points = np.ascontiguousarray(xy, dtype=np.float64)
        out = _Motion()
        if points.shape != (8, 2) or core().lv_measure(self._ptr, points.ctypes.data, time_ms, c.byref(out)):
            raise ValueError("Điểm mốc hoặc thời gian không hợp lệ.")
        values = [getattr(out, name) for name, _ in out._fields_]
        return Motion(*(v if math.isfinite(v) else None for v in values))


def crop(rgb: np.ndarray, anchors: np.ndarray) -> tuple[np.ndarray, float]:
    rgb = rgb_input(rgb)
    xy = np.ascontiguousarray(anchors, dtype=np.float64)
    patch = np.empty((88, 88), np.uint8)
    coverage = c.c_double()
    if xy.shape != (4, 2) or core().lv_crop(rgb.ctypes.data, rgb.shape[1], rgb.shape[0],
                                           xy.ctypes.data, patch.ctypes.data, c.byref(coverage)):
        raise ValueError("Không thể căn chỉnh miệng.")
    return patch, coverage.value


def normalize(crops: np.ndarray) -> np.ndarray:
    if (crops.dtype != np.uint8 or crops.ndim != 3 or crops.shape[1:] != (88, 88)
            or not 1 <= crops.shape[0] <= 500):
        raise ValueError("Chuỗi phải gồm 1–500 ảnh xám uint8 kích thước 88×88.")
    crops = np.ascontiguousarray(crops)
    data = np.empty((1, 1, *crops.shape), np.float32)
    if core().lv_normalize(crops.ctypes.data, len(crops), data.ctypes.data):
        raise RuntimeError("Không thể chuẩn hóa chuỗi khẩu hình.")
    return data
