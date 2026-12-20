"""Explicit local video benchmark. Reports contain no video paths or transcripts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from time import monotonic, sleep
import unicodedata


def distance(ref, hypothesis):
    if len(hypothesis) > len(ref):
        return distance(hypothesis, ref)
    prev = list(range(len(hypothesis) + 1))
    for i, left in enumerate(ref, start=1):
        current = [i]
        for j, right in enumerate(hypothesis, start=1):
            current.append(min(prev[j] + 1, current[-1] + 1, prev[j - 1] + (left != right)))
        prev = current
    return prev[-1]


def errors(reference: str, hypothesis: str) -> dict:
    def words(s):
        normalized = unicodedata.normalize("NFC", s).casefold().replace("’", "'").replace("‘", "'")
        return re.findall(r"[^\W_]+(?:'[^\W_]+)?", normalized)
    ref, hyp = words(reference), words(hypothesis)
    if not ref:
        raise ValueError("Bản chép chuẩn không có từ.")
    a, b = "".join(ref), "".join(hyp)
    by_word, by_char = distance(ref, hyp), distance(a, b)
    return dict(reference_words=len(ref), word_edits=by_word, wer=by_word / len(ref),
                reference_chars=len(a), char_edits=by_char, cer=by_char / len(a))


def benchmark(path: str, backend: str, reference: Path | None, show_text: bool,
              model_id: str, quality: str, decoder: str, short_phrases: bool = True) -> dict:
    import numpy as np
    import psutil
    from lipvision.transport import Task, Request
    from lipvision.settings import Settings
    from lipvision.registry import Catalogue, local_file

    start = monotonic()
    model = Catalogue().require(model_id)
    settings = Settings(model=model.id, language=model.language, backend=backend, quality=quality,
                        decoder=decoder, short_phrases=short_phrases)
    task = Task(Request("analyze", settings, str(local_file(path))))
    child = psutil.Process(task.process.pid)
    report = {"backend_requested": backend, "short_phrases": short_phrases, "score_kinds": {}}
    timings, texts, tracking, delays = [], [], [], []
    peak, max_queue = 0, 0
    memory_samples: dict[int, float] = {}
    last_print, last_progress, last_end = start, start, 0
    try:
        while not task.closed:
            events = task.poll()
            frame = task.frames.read()
            now = monotonic()
            if frame:
                tracking.append(frame.info["tracking_ms"])
                max_queue = max(max_queue, frame.info["queue"])
                last_progress = now
                if now - last_print > 10:
                    print(f"{frame.info['at'] / 1000:.1f} s video · {frame.info['processed']} khung",
                          flush=True, file=sys.stderr)
                    last_print = now
            if now - last_progress > 120:
                raise TimeoutError("Không nhận được tín hiệu tiến độ sau 120 giây.")
            try:
                mem = child.memory_info()
                peak = max(peak, getattr(mem, "peak_wset", mem.rss))
                duration = report.get("media", {}).get("duration_ms")
                if frame and duration:
                    decile = min(10, max(1, int(frame.info["at"] * 10 / duration) + 1))
                    memory_samples[decile * 10] = round(mem.rss / 2**20, 1)
            except psutil.Error:
                pass
            for event in events:
                kind = event.pop("type")
                if kind in ("error", "model_error"):
                    raise RuntimeError(event["message"])
                if kind == "warning":
                    print(event["message"], flush=True, file=sys.stderr)
                if kind == "media":
                    report["media"] = event
                elif kind == "loaded":
                    report.update(event)
                elif kind == "result":
                    timings.append(event["latency_ms"])
                    delays.append(event["end_to_end_ms"])
                    report["backend"] = event["backend"]
                    cue = event["cue"]
                    if cue:
                        if not last_end <= cue["start_ms"] < cue["end_ms"]:
                            raise ValueError("Mốc phụ đề không theo thứ tự.")
                        last_end = cue["end_ms"]
                        texts.append(cue["text"])
                        kinds = report["score_kinds"]
                        kinds[cue["score_kind"]] = kinds.get(cue["score_kind"], 0) + 1
                        if show_text:
                            print(cue["start_ms"], cue["end_ms"], cue["text"], flush=True)
                elif kind == "done":
                    report.update(event)
            sleep(0.012)
    finally:
        task.close()
    report["wall_s"] = monotonic() - start
    report["decoder"] = decoder if model.adapter == "vietlip_so17" else "ctc"
    report["quality"] = quality
    duration = report.get("media", {}).get("duration_ms")
    if duration:
        report["real_time_factor"] = report["wall_s"] * 1000 / duration
    if report.get("elapsed"):
        report["average_fps_worker"] = report["processed"] / report["elapsed"]
    report["child_peak_mib"] = peak / 2**20
    report["max_queue_observed"] = max_queue
    report["rss_mib_by_progress_percent"] = memory_samples
    report["preview_samples"] = len(tracking)
    for name, values in (("inference_ms", timings), ("tracking_ms", tracking),
                         ("end_to_end_ms", delays)):
        if values:
            report[name] = {"median": float(np.median(values)), "p95": float(np.percentile(values, 95))}
    if reference:
        report.update(errors(local_file(reference).read_text("utf-8-sig"), " ".join(texts)))
    return report


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.devtools import environment
    parser = argparse.ArgumentParser()
    parser.add_argument("video")
    parser.add_argument("--reference", type=Path, help="Plain matching transcript in UTF-8")
    parser.add_argument("--backend", choices=["cpu", "auto", "gpu", "gpu1"], default="cpu")
    parser.add_argument("--model", default="vietlip-so17")
    parser.add_argument("--decoder", choices=["ctc", "beam"], default="ctc")
    parser.add_argument("--quality", choices=["low", "balanced", "high"], default="balanced")
    parser.add_argument("--show-text", action="store_true")
    parser.add_argument("--standard", action="store_true", help="Disable short-phrase segmentation and search")
    args = parser.parse_args()
    environment()
    result = benchmark(args.video, args.backend, args.reference, args.show_text,
                         args.model, args.quality, args.decoder, not args.standard)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
