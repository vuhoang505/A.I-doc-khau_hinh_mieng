"""Local resource counters. NVML is optional and never identifies a DirectML device."""
from __future__ import annotations

import ctypes as c
from importlib.metadata import PackageNotFoundError, version
import os
from pathlib import Path
import platform
import sys

import psutil

from .registry import Catalogue, FACE, ModelError


class _Util(c.Structure):
    _fields_ = [("gpu", c.c_uint), ("memory", c.c_uint)]


class _Memory(c.Structure):
    _fields_ = [("total", c.c_ulonglong), ("free", c.c_ulonglong), ("used", c.c_ulonglong)]


class Nvidia:
    def __init__(self):
        self.lib = None
        self.handle = c.c_void_p()
        self.name = ""
        if os.name != "nt":
            return
        location = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvml.dll"
        if not location.is_file():
            return
        try:
            lib = c.WinDLL(str(location))
            if lib.nvmlInit_v2() != 0:
                return
            self.lib = lib
            if lib.nvmlDeviceGetHandleByIndex_v2(0, c.byref(self.handle)):
                self.close()
                return
            name = c.create_string_buffer(128)
            if not lib.nvmlDeviceGetName(self.handle, name, 128):
                self.name = name.value.decode("utf-8", errors="replace")
        except (AttributeError, OSError):
            self.close()

    def sample(self) -> dict:
        info = {}
        if self.lib is not None:
            usage, memory = _Util(), _Memory()
            try:
                if not self.lib.nvmlDeviceGetUtilizationRates(self.handle, c.byref(usage)):
                    info["gpu"] = usage.gpu
                if not self.lib.nvmlDeviceGetMemoryInfo(self.handle, c.byref(memory)):
                    info["vram_used"] = memory.used / 2**20
                    info["vram_total"] = memory.total / 2**20
            except (AttributeError, OSError):
                self.close()
        return info

    def close(self):
        if self.lib is not None:
            try:
                self.lib.nvmlShutdown()
            except (AttributeError, OSError):
                pass
            self.lib = None


class Monitor:
    def __init__(self):
        self.parent = psutil.Process()
        self.card: Nvidia | None = None
        self._started = False

    def sample(self, child_pid: int | None = None, *, gpu=True) -> dict:
        if gpu and self.card is None:
            self.card = Nvidia()
        ram = psutil.virtual_memory()
        rss = self.parent.memory_info().rss
        if child_pid:
            try:
                rss += psutil.Process(child_pid).memory_info().rss
            except psutil.Error:
                pass
        percent = psutil.cpu_percent(interval=None)
        result = dict(cpu=percent if self._started else None, ram=ram.percent,
                      available=ram.available / 2**20, rss=rss / 2**20,
                      gpu_name=self.card.name if self.card else "",
                      **(self.card.sample() if gpu and self.card else {}))
        self._started = True
        return result

    def close(self):
        if self.card is not None:
            self.card.close()
            self.card = None


def inspect_system(catalogue: Catalogue) -> list[tuple[str, str]]:
    from .native import core
    from .recognition import providers
    flags = core().lv_simd()
    rows = [
        ("Hệ điều hành", platform.platform()),
        ("Python", sys.version.split()[0] + " · " + platform.machine()),
        ("Lõi C++", f"ABI {core().lv_abi()} · {core().lv_threads()} luồng logic"),
        ("SIMD", " · ".join(item for i, item in enumerate(("SSE2", "AVX", "AVX2"))
                            if flags & (1 << i)) or "Không xác định"),
        ("RAM khả dụng", f"{psutil.virtual_memory().available / 2**30:.2f} GiB"),
        ("Backend có trong runtime", ", ".join(providers()) or "Thiếu ONNX Runtime"),
    ]
    for dependency in ("PySide6-Essentials", "av", "numpy", "opencv-contrib-python",
                       "mediapipe", "onnxruntime-directml", "torch", "sentencepiece", "psutil"):
        try:
            installed = version(dependency)
        except PackageNotFoundError:
            installed = "Thiếu"
        rows.append((dependency, installed))
    try:
        FACE.check(catalogue.root)
        rows.append(("Face Landmarker", "Đúng SHA-256"))
    except (OSError, ModelError) as exc:
        rows.append(("Face Landmarker", str(exc)))
    for model in catalogue.models.values():
        rows.append((model.name, model.status(catalogue.root, full=True)))
    rows.extend(("Lỗi manifest", error) for error in catalogue.errors)
    return rows
