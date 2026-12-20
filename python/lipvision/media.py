"""Explicit camera acquisition and video-only file decoding."""
from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass
import math
from pathlib import Path
from time import perf_counter
from typing import Iterator

import av
import cv2
import numpy as np

from .formats import DEMUXERS, MAX_SIDE
from .native import Frame
from .registry import local_file


class MediaError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class VideoInfo:
    width: int
    height: int
    duration_ms: int | None
    fps: float | None
    codec: str


def dimensions(width: int, height: int, limit: int) -> tuple[int, int]:
    if (min(width, height) < 16 or max(width, height) > 8192
            or width * height > 34_000_000 or not 16 <= limit <= MAX_SIDE):
        raise MediaError("Độ phân giải không hợp lệ hoặc vượt giới hạn an toàn.")
    scale = min(1.0, limit / max(width, height))
    return max(2, round(width * scale)), max(2, round(height * scale))


def _reject_external(*_args, **_kwargs):
    raise MediaError("Video tham chiếu tài nguyên bên ngoài.")


class Video:
    def __init__(self, path: str | Path, limit: int = 960):
        self.path = local_file(path)
        if self.path.suffix.lower() not in DEMUXERS:
            raise MediaError("Định dạng không hỗ trợ. Chọn video cục bộ MP4, MKV, WebM, AVI hoặc MOV.")
        if self.path.stat().st_size < 32:
            raise MediaError("Video trống hoặc hỏng.")
        self.limit = limit
        self.stack = ExitStack()

    def __enter__(self):
        try:
            handle = self.stack.enter_context(self.path.open("rb"))
            demuxer = DEMUXERS[self.path.suffix.lower()]
            options = {"protocol_whitelist": "file", "probesize": "5000000",
                       "analyzeduration": "4000000", "max_streams": "32"}
            if demuxer == "mov":
                options.update(enable_drefs="0", use_absolute_path="0")
            self.container = self.stack.enter_context(av.open(
                handle, mode="r", format=demuxer, options=options, io_open=_reject_external))
            self.stream = next((stream for stream in self.container.streams.video
                                if not stream.disposition.attached_pic & stream.disposition), None)
            if self.stream is None:
                raise MediaError("Tệp không có luồng hình ảnh.")
            s = self.stream
            dimensions(s.width, s.height, self.limit)
            s.thread_count = 2
            s.codec_context.options = {"max_pixels": "34000000"}
            self.origin = s.start_time or 0
            duration = (float(s.duration * s.time_base) if s.duration and s.time_base
                        else (self.container.duration or 0) / av.time_base)
            framerate = float(s.average_rate or s.guessed_rate or 0)
            self.info = VideoInfo(s.width, s.height,
                                  int(duration * 1000) if 0 < duration < 2_147_000 else None,
                                  framerate if 0.1 <= framerate <= 500 else None, s.codec_context.name)
            return self
        except (av.FFmpegError, OSError, ValueError, OverflowError, ZeroDivisionError) as exc:
            self.stack.close()
            raise MediaError("Không mở được video. Kiểm tra tệp và codec.") from exc
        except Exception:
            self.stack.close()
            raise

    def __exit__(self, *args):
        self.stack.close()

    def _frame(self, frame, at: float, acquired: float) -> Frame:
        width, height = dimensions(frame.width, frame.height, self.limit)
        rgb = frame.reformat(width=width, height=height, format="rgb24").to_ndarray()
        turns = round(getattr(frame, "rotation", 0) / 90) % 4
        if turns:
            rgb = np.ascontiguousarray(np.rot90(rgb, turns))
        return Frame(rgb, at, acquired)

    def frames(self, start_ms: float = 0, seek: bool = False, sample_hz: int | None = None) -> Iterator[Frame]:
        """Read presentation times relative to the start of the video stream; never decode audio."""
        s = self.stream
        if not math.isfinite(start_ms) or start_ms < 0:
            raise ValueError("Mốc tua không hợp lệ.")
        if sample_hz is not None and not 1 <= sample_hz <= 120:
            raise ValueError("Tốc độ lấy mẫu không hợp lệ.")
        step = 1000 / (self.info.fps or 25)
        if self.info.duration_ms:
            start_ms = min(start_ms, max(0.0, self.info.duration_ms - step))
        previous, count, next_sample = None, 0, start_ms
        preceding = None
        self.skipped = 0
        try:
            if seek or start_ms:
                if not s.time_base:
                    raise MediaError("Luồng video không có mốc thời gian để tua.")
                target = int(start_ms / (1000 * float(s.time_base))) + self.origin
                self.container.seek(target, stream=s, backward=True, any_frame=False)
            for frame in self.container.decode(s):
                acquired = perf_counter()
                if frame.pts is not None and frame.time_base:
                    at = max(0.0, (frame.pts - self.origin) * float(frame.time_base) * 1000.0)
                else:
                    at = previous + step if previous is not None else start_ms
                if previous is not None and at <= previous:
                    at = previous + step
                previous = at
                if at + 0.01 < start_ms:
                    preceding = (frame, at, acquired)
                    continue
                preceding = None
                if sample_hz:
                    tolerance = min(step, 1000.0 / sample_hz) * 0.5
                    if at + tolerance + 0.01 < next_sample:
                        self.skipped += 1
                        continue
                    interval = 1000.0 / sample_hz
                    next_sample += interval * max(1, math.floor((at - next_sample) / interval) + 1)
                count += 1
                yield self._frame(frame, at, acquired)
            if not count and preceding is not None:
                # Some containers end after the last picture. Keep the actual video PTS.
                count = 1
                yield self._frame(*preceding)
        except (av.FFmpegError, OSError, ValueError, OverflowError) as exc:
            raise MediaError("Lỗi giải mã hoặc tua video. Hãy kiểm tra lại tệp.") from exc
        if not count:
            raise MediaError("Không có khung hình đọc được ở vị trí này.")


class Camera:
    """The only activation point for physical image capture."""

    def __init__(self, index: int, resolution: tuple[int, int], fps: int,
                 limit: int, factory=None):
        if not 0 <= index <= 31 or fps not in (15, 25, 30, 60):
            raise MediaError("Thông số camera không hợp lệ.")
        dimensions(*resolution, limit)
        self.index, self.resolution, self.fps, self.limit = index, resolution, fps, limit
        self.factory = factory or cv2.VideoCapture
        self.capture = None

    def __enter__(self):
        try:
            self.capture = self.factory(self.index, cv2.CAP_MSMF)
            if not self.capture.isOpened():
                raise MediaError("Không mở được camera. Kiểm tra thiết bị, quyền riêng tư và ứng dụng đang dùng.")
            self.capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.resolution[0])
            self.capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.resolution[1])
            self.capture.set(cv2.CAP_PROP_FPS, self.fps)
            return self
        except Exception:
            self.close()
            raise

    def frames(self) -> Iterator[Frame]:
        misses, start = 0, None
        while True:
            ok, bgr = self.capture.read()
            now = perf_counter()
            if not ok or bgr is None or not bgr.size:
                misses += 1
                if misses >= 3:
                    raise MediaError("Camera đã ngắt kết nối hoặc không gửi hình ảnh.")
                continue
            misses = 0
            if start is None:
                start = now
            h, w = bgr.shape[:2]
            size = dimensions(w, h, self.limit)
            if size != (w, h):
                bgr = cv2.resize(bgr, size, interpolation=cv2.INTER_AREA)
            yield Frame(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), (now - start) * 1000, now)

    def close(self):
        if self.capture is not None:
            self.capture.release()
            self.capture = None

    def __exit__(self, *args):
        self.close()
