"""Measure widget responsiveness on a licensed file. No visible desktop, camera or saved frames."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from time import perf_counter, sleep


def measure(language: str) -> dict:
    if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
        raise RuntimeError("This test is restricted to the offscreen plugin.")

    import psutil
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QApplication
    from lipvision.registry import EN_ID, VI_ID
    from lipvision.settings import Settings
    from lipvision.ui.theme import configure_fonts
    from lipvision.ui.window import Window
    from scripts.samples import CACHE, PSA_HASH, sample, verified

    source = verified(CACHE / "psa.webm", PSA_HASH) if language == "en" else sample(5)
    app = QApplication.instance() or QApplication([])
    if app.platformName() != "offscreen":
        raise RuntimeError("Unsupported Qt platform")
    app.setStyle("Fusion")
    configure_fonts(app)
    model = EN_ID if language == "en" else VI_ID
    window = Window(Settings(model=model, language=language, backend="cpu"))
    window.resize(1290, 800)
    window._density()
    process = psutil.Process()
    ticks, paints, memory = [], [], []
    timer = QTimer()
    timer.setTimerType(Qt.TimerType.PreciseTimer)
    timer.timeout.connect(lambda: ticks.append(perf_counter()))
    try:
        window.select_video(source)
        deadline = perf_counter() + 60
        while window.video.feed.frame.isNull():
            app.processEvents()
            if perf_counter() > deadline or not window.task:
                raise RuntimeError("Preview did not start.")
            sleep(0.002)
        if window.isVisible() or window.grab().isNull():
            raise RuntimeError("Offscreen frame unavailable.")

        start = perf_counter()
        ticks.append(start)
        timer.start(16)
        window.video.start.click()
        last = None
        next_sample = start
        while window.task is not None:
            app.processEvents()
            now = perf_counter()
            if now - start > 300 or window.isVisible() or window.running == "live":
                raise RuntimeError("Invalid widget benchmark state.")
            if window.running == "analyze":
                key = window.video.feed.frame.cacheKey()
                if last != key and not window.video.feed.frame.isNull():
                    last = key
                    before = perf_counter()
                    if window.grab().isNull():
                        raise RuntimeError("Could not render offscreen.")
                    paints.append((perf_counter() - before) * 1000)
                if now >= next_sample:
                    try:
                        child = psutil.Process(window.task.process.pid)
                        memory.append((process.memory_info().rss, child.memory_info().rss))
                    except psutil.Error:
                        pass
                    next_sample = now + 0.25
            sleep(0.002)
        timer.stop()
        end = perf_counter()
        if (window.video.progress.value() != 1000 or not window.cues or not memory or not paints
                or window.editor.grid.rowCount() != len(window.cues)
                or window.video.timeline.count() != len(window.cues)):
            raise RuntimeError("Analysis did not complete successfully.")
        gaps = [(b - a) * 1000 for a, b in zip(ticks, ticks[1:] + [end])]
        result = dict(model=model, mode="offscreen 1290x800, no physical camera", wall_s=end-start,
                      qt_probe_interval_ms=16, timer_events=len(ticks) - 1, renders=len(paints),
                      cues=len(window.cues), gaps_above_100ms=sum(g > 100 for g in gaps),
                      max_parent_rss_mib=max(a for a, _ in memory) / 2**20,
                      max_combined_rss_mib=max(a + b for a, b in memory) / 2**20)
        for name, values in (("event_gap_ms", gaps), ("offscreen_render_ms", paints)):
            ordered = sorted(values)
            result[name] = {key: ordered[round((len(ordered)-1) * p)]
                            for key, p in (("p50", .5), ("p95", .95), ("p99", .99), ("max", 1))}
        return result
    finally:
        timer.stop()
        window.dirty = False  # Test-only cues are discarded without a modal dialog.
        window.close()
        window.deleteLater()
        app.processEvents()


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.devtools import environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", choices=["vi", "en"], default="vi")
    args = parser.parse_args()
    environment()
    print(json.dumps(measure(args.language), indent=2))
