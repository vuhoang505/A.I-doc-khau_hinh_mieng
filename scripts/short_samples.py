"""Opt-in short VSR research fixtures. Never imported by the app or model."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import struct
import sys
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
from scripts.samples import CACHE, VLR, _entry, _save, verified

MIRROR = "https://www.kaggle.com/api/v1/datasets/download/apoorvwatsky/miraclvc1"


def cases():
    return json.loads((ROOT / "benchmarks" / "short_samples.json").read_text("utf-8"))


def paths(case):
    key = case["key"]
    if re.fullmatch(r"V[0-9]{1,2}", key):
        video = CACHE / ("vlr-4.mp4" if key == "V1" else f"short-vlr4-{key[1:]}.mp4")
        return video, video.with_suffix(".csv")
    if not re.fullmatch(r"[FM][0-9]{2}-(08|09|10)(-02)?", key):
        raise ValueError("Unknown fixture")
    return CACHE / f"short-miracl-{key}.frames", None


def media(case):
    return verified(paths(case)[0], case["sha256"])


def _range(url, start, size):
    if not 0 < size <= 2_000_000 or start < 0:
        raise ValueError("Invalid fixture range")
    span = f"{start}-{start + size - 1}"
    headers = {"Range": "bytes=" + span, "Accept-Encoding": "identity",
               "User-Agent": "Lipvision/0.2 (local visual speech evaluation)"}
    with urlopen(Request(url, headers=headers), timeout=50) as response:
        if (not response.url.startswith("https://") or response.status != 206
                or not response.headers.get("Content-Range", "").startswith(f"bytes {span}/")):
            raise ValueError("HTTPS range not supported")
        data = response.read(size + 1)
    if len(data) != size:
        raise ValueError("Incomplete fixture")
    return data


def _pictures(case, raw):
    person, word, *take = case["key"].split("-")
    attempt = take[0] if take else "01"
    if not 1 <= case["images"] <= 35:
        raise ValueError("Invalid frame count")
    result = bytearray()
    for i in range(1, case["images"] + 1):
        name = f"dataset/dataset/{person}/words/{word}/{attempt}/color_{i:03d}.jpg"
        jpg = _entry(raw, name, 300_000)
        if not jpg.startswith(b"\xff\xd8") or not jpg.endswith(b"\xff\xd9"):
            raise ValueError("Missing JPEG frame")
        result.extend(struct.pack("<I", len(jpg)))
        result.extend(jpg)
    return result


def obtain(case):
    if CACHE.resolve() != CACHE:
        raise ValueError("Invalid cache path")
    CACHE.mkdir(exist_ok=True)
    path, csv = paths(case)
    if not path.exists() or (csv and not csv.exists()):
        raw = _range(VLR.format(4) if csv else MIRROR, case["offset"], case["size"])
        if csv:
            _save(csv, _entry(raw, case["name"] + ".csv", 8192), case["labels"])
            data = _entry(raw, case["name"] + ".mp4", 2_000_000)
        else:
            data = _pictures(case, raw)
        _save(path, data, case["sha256"])
    media(case)
    if csv:
        verified(csv, case["labels"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", required=True, action="store_true",
                        help="Download missing research-only samples. See THIRD_PARTY_NOTICES.md.")
    parser.add_argument("--language", choices=["vi", "en"])
    args = parser.parse_args()
    for item in cases():
        if not args.language or ("vi" if "end_ms" in item else "en") == args.language:
            obtain(item)
            print(item["key"], "OK", flush=True)
