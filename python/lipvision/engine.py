"""Runs inside a disposable worker process. No Qt objects or network requests."""
from __future__ import annotations

from collections import deque
from dataclasses import asdict
import json
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread
from time import perf_counter, sleep

import cv2

from .formats import EDGES, MAX_BYTES
from .media import Camera, Video
from .native import Frame, FrameQueue
from .recognition import adapter_for
from .registry import Catalogue, MOTION_ONLY
from .sequence import Segment, Segmenter
from .subtitles import Cue
from .tracking import Observation, Tracker
from .transport import Control, Latest, Request


class Rate:
    def __init__(self):
        self.samples = deque(maxlen=48)

    def tick(self) -> float | None:
        now = perf_counter()
        if self.samples and now - self.samples[-1] > 1:
            self.samples.clear()
        self.samples.append(now)
        if len(self.samples) < 2 or now <= self.samples[0]:
            return None
        return (len(self.samples) - 1) / (now - self.samples[0])


class Emitter:
    def __init__(self, output):
        self.output, self.lock = output, Lock()

    def __call__(self, event: str, **values):
        message = json.dumps({"type": event, **values}, ensure_ascii=False, allow_nan=False).encode("utf-8")
        with self.lock:
            self.output.send_bytes(message)


class Reader:
    """One producer. Analysis applies backpressure. Live capture drops the oldest full slot."""

    def __init__(self, request: Request, control: Control, emit):
        self.req, self.ctrl, self.emit = request, control, emit
        self.queue = FrameQueue(3, MAX_BYTES)
        self.thread = Thread(target=self._read, name="Capture", daemon=True)
        self.error = None
        self.fps = None
        self.total = self.skipped = 0
        self.end_ms = None
        self.stop = Event()

    def _read(self):
        cfg = self.req.settings
        live = self.req.kind == "live"
        rate = Rate()
        try:
            if self.stop.is_set() or self.ctrl.abort.value or self.ctrl.finish.value:
                return
            limit = EDGES[cfg.quality]
            source = (Camera(cfg.camera, cfg.size, cfg.fps, limit) if live
                      else Video(self.req.path, limit))
            with source:
                if live:
                    self.ctrl.camera.value = 1
                    self.emit("camera", active=True)
                    frames = source.frames()
                else:
                    self.end_ms = source.info.duration_ms
                    self.emit("media", **asdict(source.info))
                    frames = source.frames(sample_hz=25)
                for frame in frames:
                    if self.stop.is_set() or self.ctrl.abort.value or self.ctrl.finish.value:
                        break
                    self.fps = rate.tick()
                    self.total += 1
                    if not live:
                        self.skipped = source.skipped
                    while not self.queue.push(frame, drop=live):
                        if self.stop.is_set() or self.ctrl.abort.value:
                            return
        except EOFError:
            pass
        except Exception as exc:
            self.error = exc
        finally:
            self.queue.close()
            if live:
                self.ctrl.camera.value = 0
                self.emit("camera", active=False)

    def close(self):
        self.stop.set()
        self.queue.close()
        self.thread.join(timeout=0.6)


class Inference:
    """A single lazy session with a two-segment input queue."""

    def __init__(self, request: Request, ctrl: Control, emit):
        self.req, self.ctrl, self.emit = request, ctrl, emit
        self.pending = Queue(maxsize=2)
        self.disabled = False
        self.dropped = self.segments = self.cues = 0
        self.backend = ""
        self.latency = self.end_to_end = None
        self.thread = Thread(target=self._consume, name="VisualCTC", daemon=True)
        self.load_requested = Event()
        self.prepared = Event()
        self.decoding = Event()
        self.finished = Event()
        self.thread.start()

    def submit(self, segment: Segment | None):
        if segment is None:
            return False
        self.load_requested.set()
        while not self.disabled and not self.ctrl.abort.value:
            try:
                self.pending.put(segment, timeout=0.04)
                return True
            except Full:
                if self.req.kind == "live":
                    self.dropped += 1
                    if self.dropped == 1:
                        self.emit("warning", message="Suy luận chậm. Một số đoạn trực tiếp bị bỏ qua.")
                    break
        return False

    def _consume(self):
        adapter = None
        cfg = self.req.settings
        try:
            model = Catalogue().require(cfg.model, cfg.language)
            model.check(full=False)
            adapter = adapter_for(model, cfg.backend, decoder=cfg.decoder, short_phrases=cfg.short_phrases)
            notice = ""
            # A recording explicitly requests loading before capture. Files wait for motion.
            while not self.load_requested.wait(0.05):
                if self.finished.is_set() or self.ctrl.abort.value:
                    return
            if self.ctrl.abort.value:
                return
            self.emit("loading", name=model.name)
            start = perf_counter()
            adapter.load()
            self.backend = adapter.backend
            self.emit("loaded", name=model.name, backend=self.backend,
                      load_ms=(perf_counter() - start) * 1000)
            self.prepared.set()
            while not self.ctrl.abort.value:
                try:
                    segment = self.pending.get(timeout=0.05)
                except Empty:
                    if self.finished.is_set():
                        break
                    continue
                if self.ctrl.abort.value:
                    return
                self.decoding.set()
                try:
                    decoded = adapter.recognize(segment.frames)
                finally:
                    self.decoding.clear()
                if self.ctrl.abort.value:
                    return
                self.segments += 1
                self.backend, self.latency = decoded.backend, decoded.latency_ms
                self.end_to_end = (perf_counter() - segment.acquired_s) * 1000
                if adapter.notice and notice != adapter.notice:
                    notice = adapter.notice
                    self.emit("warning", message=notice)
                cue = None
                # A malformed byte-fallback piece must not terminate subsequent
                # recognition (for example a control code rejected by Cue).
                if decoded.text and decoded.text.isprintable() and "\ufffd" not in decoded.text:
                    cue = asdict(Cue.predicted(segment.start_ms, segment.end_ms, decoded.text,
                                               model.id, model.language, decoded.score, decoded.score_kind,
                                               decoded.alternatives))
                    self.cues += 1
                self.emit("result", cue=cue, backend=self.backend, latency_ms=self.latency,
                          end_to_end_ms=self.end_to_end, segments=self.segments)
                del segment
        except Exception as exc:
            self.disabled = True
            self.backend = ""
            self.emit("model_error", message=f"{str(exc)[:420]} Chuyển sang phân tích môi.")
        finally:
            self.prepared.set()
            if adapter:
                adapter.release()

    def close(self):
        self.finished.set()
        while self.thread.is_alive() and not self.ctrl.abort.value:
            self.thread.join(0.08)


class Pipeline:
    def __init__(self, request: Request, ctrl: Control, frames: Latest, emit):
        self.request, self.ctrl, self.frames, self.emit = request, ctrl, frames, emit
        self.start = perf_counter()
        self.tracker = self.infer = None
        self.segmenter = Segmenter(file_input=request.kind == "analyze",
                                   short_phrases=request.settings.short_phrases)
        self.reader = None
        self.process_rate = Rate()
        self.count = self.valid = self.overload = self.moving = 0
        self.last_at = self.last_publish = 0
        self.preview_skipped = 0
        self.last_dropped = 0
        self.last_queue = 0
        self.suspended = False
        self.boundary = 0
        self.last_info = {}

    def initialize(self):
        try:
            self.tracker = Tracker(self.request.settings.quality, self.request.kind == "live")
        except Exception as exc:
            self.emit("model_error", message=f"Chỉ xem hình. Không thể nạp bộ điểm mốc. {str(exc)[:360]}")
        if (self.tracker and self.request.kind != "preview"
                and self.request.settings.model != MOTION_ONLY):
            self.infer = Inference(self.request, self.ctrl, self.emit)
        self.emit("ready", tracking=bool(self.tracker),
                  recognition=bool(self.infer and not self.infer.disabled))
        if self.infer and self.request.kind == "live":
            # Session construction may hold the GIL for seconds. Do this before
            # opening the device so the first captured words cannot be dropped.
            self.infer.load_requested.set()
            while not self.infer.prepared.wait(0.05):
                if self.ctrl.abort.value or self.ctrl.finish.value:
                    return

    def _flush(self):
        if self.infer:
            self.infer.submit(self.segmenter.flush())

    def _process(self, frame: Frame, force=False):
        start = perf_counter()
        at = frame.media_ms
        self.last_at = at
        live = self.request.kind == "live"
        paused = live and bool(self.ctrl.paused.value)
        if self.tracker:
            try:
                if self.suspended and not paused:
                    self.tracker.geometry.reset_activity()
                obs = self.tracker.process(frame)
            except Exception as exc:
                self._flush()
                self.tracker.close()
                self.tracker = None
                self.emit("model_error", message=f"Lỗi theo dõi. Chỉ xem video. {str(exc)[:320]}")
                obs = Observation(0, "Lỗi theo dõi")
        else:
            obs = Observation(0, "Chưa có bộ điểm mốc")
        track_ms = (perf_counter() - start) * 1000
        self.count += 1
        self.valid += int(obs.usable)
        self.moving += int(obs.moving)
        if self.infer and not self.infer.disabled:
            if paused:
                self.boundary = self.ctrl.boundary.value
                if not self.suspended:
                    self._flush()
                    self.suspended = True
            else:
                self.suspended = False
                if obs.moving and obs.usable and not self.infer.load_requested.is_set():
                    self.infer.load_requested.set()
                segment = self.segmenter.feed(at, obs, frame.acquired_s)
                cut = self.ctrl.boundary.value if live else 0
                if cut != self.boundary:
                    self.boundary = cut
                    if self.tracker:
                        self.tracker.geometry.reset_activity()
                    if segment is None:
                        segment = self.segmenter.flush()
                    submitted = self.infer.submit(segment)
                    processing = self.infer.decoding.is_set() or not self.infer.pending.empty()
                    recent = bool(self.segmenter.last_end and 0 <= at - self.segmenter.last_end <= 1200)
                    self.emit("boundary", submitted=submitted, valid=segment is not None,
                              processing=processing, recent=recent)
                else:
                    self.infer.submit(segment)
        fps = self.process_rate.tick()
        now = perf_counter()
        if not force and now - self.last_publish < 1 / 32 and self.request.kind == "analyze":
            return
        self.last_publish = now
        if self.reader:
            self.last_queue, self.last_dropped = self.reader.queue.stats
        meta = {
            "at": at, "tracking": obs.metadata(), "processing_fps": fps,
            "camera_fps": self.reader.fps if live else None,
            "tracking_ms": track_ms, "frame_ms": (now - frame.acquired_s) * 1000,
            "queue": self.last_queue, "dropped": self.last_dropped,
            "sampled_out": self.reader.skipped if self.reader else 0,
            "detector_edge": self.tracker.edge if self.tracker else None,
            "pending": self.infer.pending.qsize() if self.infer else 0,
            "decoding": bool(self.infer and self.infer.decoding.is_set()),
            "phrase_ms": (round(at - self.segmenter.samples[0][0])
                          if self.segmenter.samples and self.segmenter.last_motion is not None else None),
            "quiet_ms": (round(at - self.segmenter.last_motion)
                         if self.segmenter.last_motion is not None else None),
            "dropped_segments": self.infer.dropped if self.infer else 0,
            "processed": self.count, "usable": self.valid, "moving_count": self.moving,
            "preview_missed": self.overload,
            "preview_skipped": self.preview_skipped,
        }
        self.last_info = meta
        if not self.frames.publish(frame.rgb, obs.crop, meta):
            self.overload += 1

    def run_capture(self):
        reader = self.reader = Reader(self.request, self.ctrl, self.emit)
        reader.thread.start()
        try:
            while not self.ctrl.abort.value:
                if self.ctrl.finish.value:
                    reader.stop.set()
                try:
                    frame = reader.queue.pop()
                except EOFError:
                    break
                if frame is None:
                    if reader.stop.is_set():
                        break
                    continue
                self.segmenter.duration_ms = reader.end_ms
                self._process(frame)
        finally:
            reader.close()
        if not self.ctrl.abort.value:
            self._flush()
            if self.infer and not self.infer.disabled:
                self.emit("draining")
        if reader.error is not None and not self.ctrl.abort.value:
            raise reader.error

    def run_preview(self):
        with Video(self.request.path, EDGES[self.request.settings.quality]) as video:
            self.emit("media", **asdict(video.info))
            stream = None
            revision = -1
            previous = None
            previous_wall = None
            while not self.ctrl.abort.value and not self.ctrl.finish.value:
                if self.ctrl.revision.value != revision:
                    revision = self.ctrl.revision.value
                    if stream is not None:
                        stream.close()
                    stream = video.frames(self.ctrl.seek_ms.value, seek=revision > 0)
                    if self.tracker:
                        self.tracker.reset()
                    previous = None
                elif self.ctrl.paused.value:
                    previous_wall = perf_counter()
                    sleep(0.015)
                    continue
                frame = next(stream, None)
                if frame is None:
                    if revision != self.ctrl.revision.value:
                        continue
                    self.ctrl.paused.value = 1
                    self.emit("eof")
                    while self.ctrl.revision.value == revision and not (
                            self.ctrl.abort.value or self.ctrl.finish.value):
                        sleep(0.02)
                    continue
                if previous is not None:
                    delay = min(3.0, max(0.0, (frame.media_ms - previous) / 1000))
                    target = previous_wall + delay / self.ctrl.speed.value
                    while perf_counter() < target and not (self.ctrl.abort.value or self.ctrl.finish.value
                                                          or self.ctrl.revision.value != revision):
                        if self.ctrl.paused.value:
                            target = perf_counter() + delay / self.ctrl.speed.value
                        sleep(min(0.01, max(0.0, target - perf_counter())))
                else:
                    target = perf_counter()
                if self.ctrl.abort.value or self.ctrl.finish.value:
                    break
                if revision != self.ctrl.revision.value:
                    continue
                previous, previous_wall = frame.media_ms, target
                # Keep the playhead tied to PTS at high speed. Analysis always retains
                # its own complete 25 Hz timeline, regardless of preview load.
                end = video.info.duration_ms or 0
                if perf_counter() - target > 1 / 30 and (not end or frame.media_ms < end - 80):
                    self.preview_skipped += 1
                    continue
                self._process(frame, force=True)

    def summary(self) -> dict:
        return dict(processed=self.count, usable=self.valid, moving_count=self.moving,
                    dropped=self.last_dropped, sampled_out=self.reader.skipped if self.reader else 0,
                    segments=self.infer.segments if self.infer else 0,
                    cues=self.infer.cues if self.infer else 0, skipped_segments=self.segmenter.skipped,
                    dropped_segments=self.infer.dropped if self.infer else 0,
                    at=self.last_at, elapsed=perf_counter() - self.start,
                    cancelled=bool(self.ctrl.abort.value))

    def close(self):
        try:
            if self.tracker:
                self.tracker.close()
        finally:
            if self.infer:
                self.infer.close()


def process(request: Request, ctrl: Control, frames: Latest, output):
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    emit = Emitter(output)
    pipeline = Pipeline(request, ctrl, frames, emit)
    try:
        if not ctrl.abort.value:
            pipeline.initialize()
            if ctrl.abort.value or ctrl.finish.value:
                emit("done", **pipeline.summary())
                return
            if request.kind == "preview":
                pipeline.run_preview()
            else:
                pipeline.run_capture()
    finally:
        pipeline.close()
    emit("done", **pipeline.summary())
