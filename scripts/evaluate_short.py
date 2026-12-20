"""Paired visual-only tests. Model inputs contain only cropped images and their times."""
from __future__ import annotations

import argparse
import csv
from dataclasses import replace
import json
from pathlib import Path
import re
import struct
import sys


def pictures(path, fps):
    import cv2
    import numpy as np
    from lipvision.native import Frame

    data = path.read_bytes()
    offset = n = 0
    while offset < len(data):
        size, = struct.unpack_from("<I", data, offset)
        offset += 4
        if not 0 < size <= min(300_000, len(data) - offset):
            raise ValueError("Invalid picture size")
        bgr = cv2.imdecode(np.frombuffer(data, np.uint8, size, offset), cv2.IMREAD_COLOR)
        if bgr is None or bgr.shape != (480, 640, 3):
            raise ValueError("Unexpected MIRACL frame")
        yield Frame(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), n * 1000 / fps, n / fps)
        offset += size
        n += 1


def source(case, fps=15, *, native_rate=False):
    from lipvision.media import Video
    from scripts.short_samples import media

    path = media(case)
    if "end_ms" not in case:
        yield from pictures(path, fps)
        return
    with Video(path) as video:
        if video.container.streams.audio:
            raise ValueError("Expected silent VLR input")
        for frame in video.frames(sample_hz=None if native_rate else 25):
            if frame.media_ms >= case["end_ms"]:
                break
            yield frame


def padded(frames):
    # Stress test only. Add steady bookends to exercise automatic endpointing.
    for i in range(15):
        yield replace(frames[0], media_ms=40 * i)
    for frame in frames:
        yield replace(frame, media_ms=frame.media_ms + 600)
    for i in range(1, 26):
        yield replace(frames[-1], media_ms=frames[-1].media_ms + 600 + 40 * i)


def track(case, fps, rest, *, native_rate=False):
    from lipvision.tracking import Tracker

    frames = list(source(case, fps, native_rate=native_rate))
    if "images" in case and len(frames) != case["images"]:
        raise ValueError("Wrong frame count")
    tracker = Tracker("balanced", False)
    try:
        return [(frame.media_ms, tracker.process(frame)) for frame in (padded(frames) if rest else frames)]
    finally:
        tracker.close()


def read_segments(records, model, enabled):
    from lipvision.sequence import Segmenter

    model.short_phrases = enabled
    segmenter = Segmenter(file_input=False, short_phrases=enabled)
    parts = []
    for t, obs in records:
        part = segmenter.feed(t, obs, t / 1000)
        if part is not None:
            parts.append(part)
    last = segmenter.flush()
    if last is not None:
        parts.append(last)
    return [model.recognize(part.frames) for part in parts]


def reference(case):
    from scripts.samples import verified
    from scripts.short_samples import paths

    _, labels = paths(case)
    if labels is None:
        return {"09": "hello", "08": "stop", "10": "well"}[case["key"].split("-")[1]]
    with verified(labels, case["labels"]).open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))[:case["words"]]
    if round(float(rows[-1]["End"]) * 1000) != case["end_ms"]:
        raise ValueError("Cut time differs from VLR label")
    return " ".join(row["Word"].strip() for row in rows)


def measure(outputs, ref, greeting):
    from scripts.benchmark import errors

    text = " ".join(item.text for item in outputs if item.text)
    candidates = [item for item in outputs if item.text]
    edits = errors(ref, text)
    matches = edits["word_edits"] == 0
    contains = matches or (len(candidates) == 1 and any(
        errors(ref, other)["word_edits"] == 0 for other in candidates[0].alternatives))
    return dict(exact=matches, with_choices=contains, empty=not text, no_segment=not outputs,
                read_greeting=errors(greeting, text)["word_edits"] == 0,
                includes_greeting=bool(re.search(r"\b" + greeting + r"\b", text.casefold())),
                inference_ms=round(sum(item.latency_ms for item in outputs), 1), **edits)


def totals(rows):
    return {name: {key: sum(int(r[name][key]) for r in rows)
                   for key in ("exact", "with_choices", "empty", "no_segment", "read_greeting", "includes_greeting",
                               "reference_words", "word_edits", "reference_chars", "char_edits")}
            for name in ("standard", "short")}


def evaluate(language, fps=15, rest=False, verbose=False, group="both", longer=False, native_rate=False):
    import cv2
    from scripts.benchmark import errors
    from scripts.short_samples import cases
    from lipvision.recognition import adapter_for
    from lipvision.registry import Catalogue, VI_ID, EN_ID

    cv2.setNumThreads(1)
    model = adapter_for(Catalogue().require(VI_ID if language == "vi" else EN_ID, language), "cpu")
    rows = []
    model.load()
    try:
        for case in cases():
            if ("end_ms" in case) != (language == "vi"):
                continue
            if group != "both" and (case["split"] == "repeat") != (group == "repeat"):
                continue
            if longer:
                if not case.get("phrase_ms"):
                    continue
                case = dict(case, words=5, end_ms=case["phrase_ms"])
            records = track(case, fps, rest, native_rate=native_rate)
            base = read_segments(records, model, False)
            short = read_segments(records, model, True)
            # Test labels are read only after both predictions have been finalized.
            ref = reference(case)
            greeting = "xin chào" if language == "vi" else "hello"
            target = errors(greeting, " ".join(ref.split()[:2]) if longer else ref)["word_edits"] == 0
            rows.append(dict(key=case["key"], split=case["split"], target=target,
                             frames=len(records), usable=sum(int(o.usable) for _, o in records),
                             standard=measure(base, ref, greeting), short=measure(short, ref, greeting)))
            if verbose:
                print(case["key"], [d.text for d in base], [(d.text, d.alternatives) for d in short],
                      file=sys.stderr, flush=True)
    finally:
        model.release()
    report = {}
    for split in (*sorted({r["split"] for r in rows}), "all"):
        for target in (True, False):
            selected = [r for r in rows if (split == "all" or split == r["split"]) and r["target"] == target]
            report[split + ("_greetings" if target else "_controls")] = dict(n=len(selected), **totals(selected))
    return dict(language=language, fps_assumption=fps if language == "en" else None,
                repeated_endpoints=rest, five_words=longer, native_rate=native_rate,
                group=group, report=report, samples=rows)


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.devtools import environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", choices=("vi", "en"), required=True)
    parser.add_argument("--fps", type=int, default=15, choices=(15, 20, 25, 30))
    parser.add_argument("--rest", action="store_true", help="Repeat endpoint images to test automatic segmentation")
    parser.add_argument("--group", choices=("first", "repeat", "both"), default="both")
    parser.add_argument("--longer", action="store_true", help="Use five-word Vietnamese openings where available")
    parser.add_argument("--native-rate", action="store_true", help="Feed every original VLR frame to the tracker")
    parser.add_argument("--verbose", action="store_true", help="Print model alternatives to stderr")
    args = parser.parse_args()
    if (args.longer or args.native_rate) and args.language != "vi":
        parser.error("--longer and --native-rate are only for Vietnamese clips")
    environment()
    report = evaluate(args.language, args.fps, args.rest, args.verbose, args.group, args.longer, args.native_rate)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
