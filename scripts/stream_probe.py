"""Test-only real-time replay through the live worker. Never open an imaging device."""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
from pathlib import Path
import sys
from threading import Thread
from time import perf_counter, sleep
from unittest.mock import patch


class PacedFile:
    """Read a local test video at its presentation times in place of camera input."""

    def __init__(self, path: Path, limit: int):
        from lipvision.media import Video
        self.stream = Video(path, limit)
        self.count = 0

    def __enter__(self):
        self.stream.__enter__()
        self.info = self.stream.info
        return self

    def __exit__(self, *args):
        self.stream.__exit__(*args)

    def frames(self):
        for frame in self.stream.frames():
            if not self.count:
                self.start = perf_counter()
            due = self.start + frame.media_ms / 1000
            if (wait := due - perf_counter()) > 0:
                sleep(wait)
            self.count += 1
            self.last = frame.acquired_s = perf_counter()
            yield frame


def replay(language: str) -> dict:
    import cv2
    import numpy as np
    import psutil
    from lipvision import engine
    from lipvision.formats import EDGES
    from lipvision.registry import EN_ID, VI_ID
    from lipvision.settings import Settings
    from lipvision.transport import Control, Latest, Mailbox, Request
    from scripts.samples import verified, PSA_HASH, sample, CACHE

    clip = verified(CACHE / "psa.webm", PSA_HASH) if language == "en" else sample(5)
    cfg = Settings(model=EN_ID if language == "en" else VI_ID, language=language, backend="cpu")

    context = mp.get_context("spawn")
    request = Request("live", cfg)
    control = Control(context, request)
    frames = Latest(context)
    mailbox = Mailbox(context, control)
    source = PacedFile(clip, EDGES[cfg.quality])
    failures = []
    messages, samples = [], []

    def run():
        try:
            engine.process(request, control, frames, mailbox)
        except Exception as exc:
            failures.append(exc)

    with patch.object(engine, "Camera", return_value=source), \
            patch.object(cv2, "VideoCapture", side_effect=AssertionError("Physical devices forbidden")):
        thread = Thread(target=run, daemon=True)
        started = perf_counter()
        thread.start()
        deadline = perf_counter() + 180
        while thread.is_alive():
            if perf_counter() > deadline:
                control.abort.value = 1
                thread.join(3)
                raise TimeoutError("Lượt thử quá hạn.")
            frame = frames.read()
            if frame:
                samples.append(frame.info)
            messages.extend(mailbox.drain())
            sleep(0.016)
        thread.join()
        messages.extend(mailbox.drain())
    if failures:
        raise failures[0]
    for msg in messages:
        if msg["type"] in {"error", "model_error"}:
            raise RuntimeError(msg["message"])
    finished = next(m for m in messages if m["type"] == "done")
    results = [m for m in messages if m["type"] == "result"]
    info = psutil.Process().memory_info()
    duration = source.last - source.start
    # N pictures span N-1 intervals. Include the final picture's display time when
    # measuring the number of distinct previews delivered per second of input.
    rate = (source.count - 1) / duration
    summary = dict(source="paced video file, no physical camera, no UI", model=cfg.model,
                   time_to_input_s=source.start - started,
                   file_fps=source.info.fps, supplied=source.count, supply_s=duration,
                   supplied_fps=rate, preview_samples=len(samples),
                   observed_preview_fps=rate * len(samples) / source.count,
                   queue_high_water=max(x["queue"] for x in samples),
                   peak_mib=getattr(info, "peak_wset", info.rss) / 2**20, **finished)
    for key, values in (("tracking_ms", samples), ("frame_ms", samples), ("processing_fps", samples),
                        ("latency_ms", results), ("end_to_end_ms", results)):
        data = [m[key] for m in values if m.get(key) is not None]
        if data:
            summary[key] = dict(median=float(np.median(data)), p95=float(np.percentile(data, 95)))
    return summary


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.devtools import environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", choices=["vi", "en"], default="vi")
    options = parser.parse_args()
    environment()
    print(json.dumps(replay(options.language), indent=2))
