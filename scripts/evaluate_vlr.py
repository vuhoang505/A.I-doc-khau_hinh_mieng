"""Evaluate the six fixed VLR clips. No reference enters the visual processing path."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys
from time import perf_counter


def evaluate(decoder: str, quality: str, short_phrases: bool = True) -> dict:
    import cv2
    import psutil
    from scripts.benchmark import errors
    from scripts.samples import SAMPLES, sample
    from lipvision.media import Video
    from lipvision.recognition import adapter_for
    from lipvision.registry import Catalogue, VI_ID
    from lipvision.sequence import Segmenter
    from lipvision.tracking import Tracker

    cv2.setNumThreads(1)
    model = adapter_for(Catalogue().require(VI_ID, "vi"), "cpu", decoder=decoder, short_phrases=short_phrases)
    start = perf_counter()
    model.load()
    load = perf_counter() - start
    results = []
    try:
        for n in SAMPLES:
            clock = perf_counter()
            output = []
            detector = Tracker(quality, False)
            chunker = Segmenter(file_input=True, short_phrases=short_phrases)
            processed = usable = 0
            segments = []
            try:
                with Video(sample(n)) as source:
                    if source.container.streams.audio:
                        raise ValueError("Mẫu VLR có luồng âm thanh ngoài dự kiến.")
                    chunker.duration_ms = source.info.duration_ms
                    for frame in source.frames(sample_hz=25):
                        obs = detector.process(frame)
                        processed += 1
                        usable += int(obs.usable)
                        item = chunker.feed(frame.media_ms, obs, frame.acquired_s)
                        if item is not None:
                            segments.append(item)
                    last = chunker.flush()
                    if last is not None:
                        segments.append(last)
            finally:
                detector.close()
            for item in segments:
                output.append(model.recognize(item.frames))
            elapsed = perf_counter() - clock
            # Load ASR labels only once this clip's predictions are final.
            with sample(n, "csv").open(encoding="utf-8-sig", newline="") as file:
                reference = " ".join(row["Word"].strip() for row in csv.DictReader(file))
            metrics = errors(reference, " ".join(r.text for r in output))
            results.append(dict(part=n, duration_ms=chunker.duration_ms, processed=processed, usable=usable,
                                segment_frames=[len(s.frames) for s in segments],
                                score_kinds=[r.score_kind for r in output],
                                inference_ms=[round(r.latency_ms, 1) for r in output],
                                cues=sum(bool(r.text) for r in output), elapsed_s=round(elapsed, 3), **metrics))
    finally:
        model.release()
    memory = psutil.Process().memory_info()
    totals = {field: sum(row[field] for row in results)
              for field in ("processed", "usable", "cues", "word_edits", "reference_words",
                            "char_edits", "reference_chars", "duration_ms")}
    totals["wer"] = totals["word_edits"] / totals["reference_words"]
    totals["cer"] = totals["char_edits"] / totals["reference_chars"]
    return dict(benchmark="VLR-6 · labels from ASR", decoder=decoder, quality=quality, short_phrases=short_phrases,
                load_s=round(load, 3), peak_mib=round(getattr(memory, "peak_wset", memory.rss) / 2**20, 1),
                total=totals, clips=results)


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.devtools import environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decoder", choices=["ctc", "beam"], default="ctc")
    parser.add_argument("--quality", choices=["low", "balanced", "high"], default="balanced")
    parser.add_argument("--standard", action="store_true", help="Disable short-phrase segmentation and search")
    args = parser.parse_args()
    environment()
    print(json.dumps(evaluate(args.decoder, args.quality, not args.standard), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
