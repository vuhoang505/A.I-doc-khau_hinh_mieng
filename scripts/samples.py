"""Optional, fixed evaluation clips only. Never called by the desktop or training code."""
from __future__ import annotations

import argparse
import hashlib
from html import unescape
from pathlib import Path
import re
import struct
from urllib.request import Request, urlopen
import zlib

CACHE = Path(__file__).resolve().parents[1] / ".work"
PSA = "https://upload.wikimedia.org/wikipedia/commons/f/f0/60sec_PSA_by_Wes_Studi.webm"
PSA_HASH = "aa4ec74b20322fd9f976d7878765214b55ba4393d519f4acb448553315e9a5f5"
CDC_VIDEO = "https://upload.wikimedia.org/wikipedia/commons/8/8f/Wes_Studi-_Antivirals.webm"
CDC_TRANSCRIPT = ("https://archive.cdc.gov/www_cdc_gov/digital-social-media-tools/cdctv/"
                  "anti-virals-60/antivirals-60-sec-transcript.html")
CDC_HASH = "96d45bb3b6b73a17c608e142b93077fb63ef279c77f4fb93fd11c2ab71c0aba7"
CDC_TEXT_HASH = "4b255dd4a84e78a22f3c9ab21d2c40334b6330a7a4746b52d43ef89d43d3f2da"
_TITLE = "2015-07-25_President_Obama%27s_Weekly_Address.webm"
ADDRESS = f"https://upload.wikimedia.org/wikipedia/commons/transcoded/f/f3/{_TITLE}/{_TITLE}.480p.vp9.webm"
ADDRESS_SRT = f"https://commons.wikimedia.org/wiki/TimedText:{_TITLE}.en.srt"
ADDRESS_HASH = "cc7dc4589a1cbb4c7281fa1ccccf196e567fe6dccccb0834d517963f3e49f7d5"
ADDRESS_TEXT_HASH = "322706220edb3501bae64ef6dddc07708671756e8c12d1a87a3f8342613a446d"
VLR = "https://zenodo.org/records/19709456/files/part{}.zip"
# Relative archive path without suffix, uncompressed MP4 length, SHA-256 of video and labels.
SAMPLES = {
    1: ("part1/BAIGI1/BACHA2/BACHA2_10", 332935,
        "21d05d17f7d53783f20782caaf8833c8f1f9687e226624ef3446b04221edf16d",
        "d5345e343621ff1cd3f42b91be168af548dd740db4444fae316048940f71f14d"),
    2: ("part2/BAIGI4/AIOIM113/AIOIM113_100", 323378,
        "57f4a6193cb5b6d7fbda84c9b4ed3683f5fb5d0f58a186766c122787268c77e6",
        "194c496b2a24c159bd696e97ad5ea6a13a2dcc88de9ef464231afe807e2ddef0"),
    3: ("part3/CAYNE1/ANHTH7/ANHTH7_10", 171071,
        "d97270ba650f82ee82d7bf21832e881c3c7c757b0e4cddb11372a0e8fedc4e05",
        "5752a8bfe3e73510e0497408ed36bfb8df525f0bce63d99eb2f9304f914dc4ce"),
    4: ("part4/HAVEA12/MOICH251/MOICH251_1", 431954,
        "79fd7e562c69f5705b66eb886d36c03a303d59c46bd9fd43ec01a992c0c3a15a",
        "8125eebade0bd14019a9a23c15f35fef79737b2472676aa43a8aef0cacf4df21"),
    5: ("part5/HAVEA12/10NAM181/10NAM181_100", 1033352,
        "36ed6c4753c91af147bf38cdc4b1813065b33706778249e6e49b5c17dd0ca91b",
        "11676711d16c5045a39796e798a31a04eefd58699bc2cf0b4964988b7880b6b0"),
    6: ("part6/DAYHO3/BAI1136/BAI1136_10", 1564660,
        "6e50027e053ae654cdc0b34a9d2d12821a0578cb7ae79ebbba00df29210cae63",
        "9deaabcab11d5917ee87f93a98849df6e892099d6b83a17e68f4bee2a7902f7f"),
}


def verified(path: Path, expected: str) -> Path:
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"SHA-256 không khớp mẫu thử {path.name}.")
    return path


def sample(index: int, ext: str = "mp4") -> Path:
    if ext not in ("mp4", "csv"):
        raise ValueError("Đuôi tệp phải là mp4 hoặc csv.")
    return verified(CACHE / f"vlr-{index}.{ext}", SAMPLES[index][2 if ext == "mp4" else 3])


def _get(url: str, length: int, partial: bool) -> bytes:
    headers = {"User-Agent": "Lipvision/0.1 (visual speech evaluation)"}
    if partial:
        headers["Range"] = f"bytes=0-{length - 1}"
    with urlopen(Request(url, headers=headers), timeout=45) as response:
        if not response.url.startswith("https://") or (partial and response.status != 206):
            raise ValueError("Nguồn không hỗ trợ tải phần mẫu qua HTTPS.")
        data = response.read(length + 1)
        if len(data) != length:
            raise ValueError("Kích thước mẫu không khớp.")
        return data


def _entry(buf: bytes, name: str, limit: int) -> bytes:
    # A bounded local ZIP segment, never extract archive paths or execute files.
    pos = buf.index(name.encode("ascii"))
    if pos < 30:
        raise ValueError("Không tìm thấy mục mẫu.")
    header = struct.unpack_from("<4s5H3L2H", buf, pos - 30)
    if header[0] != b"PK\x03\x04" or header[3] != 8 or header[-2] != len(name):
        raise ValueError("Cấu trúc ZIP mẫu đã thay đổi.")
    inflater = zlib.decompressobj(-15)
    result = inflater.decompress(buf[pos + header[-2] + header[-1]:], limit + 1)
    if not inflater.eof or len(result) > limit:
        raise ValueError("Mẫu nén vượt giới hạn.")
    return result


def _save(path: Path, data: bytes, expected: str):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Không lưu mẫu sai SHA-256 {path.name}.")
    if not path.exists():
        with path.open("xb") as out:
            out.write(data)
    verified(path, expected)


def _text_page(url: str) -> str:
    request = Request(url, headers={"User-Agent": "Lipvision/0.1 (visual speech evaluation)"})
    with urlopen(request, timeout=40) as response:
        source = response.read(1024**2 + 1)
        if len(source) > 1024**2 or not response.url.startswith("https://"):
            raise ValueError("Nguồn bản lời đã thay đổi.")
    return source.decode("utf-8")


def _english_reference() -> bytes:
    paragraphs = re.findall(r"<p\b[^>]*>.+?</p>", _text_page(CDC_TRANSCRIPT), re.S | re.I)
    spoken = [p for p in paragraphs if "Wes Studi speaking" in p]
    if len(spoken) != 1:
        raise ValueError("Không xác định được phần lời trong trang CDC.")
    text = unescape(re.sub("<[^>]*>", " ", spoken[0]))
    return " ".join(re.sub(r"\[[^\]]+\]", " ", text).split()).encode("utf-8")


def _address_reference() -> bytes:
    elements = re.findall(r"<pre[^>]*>(.*?)</pre>", _text_page(ADDRESS_SRT), re.S)
    if not elements:
        raise ValueError("Không tìm thấy phụ đề tiếng Anh.")
    captions = unescape(elements[0])
    lines = [s.strip() for s in captions.splitlines() if s.strip() and "-->" not in s
             and not s.strip().isdigit()]
    return " ".join(lines).removeprefix("The President: ").strip().encode("utf-8")


def obtain():
    if CACHE.resolve() != CACHE:
        raise ValueError("Thư mục tạm không hợp lệ.")
    CACHE.mkdir(exist_ok=True)
    psa = CACHE / "psa.webm"
    if not psa.exists():
        _save(psa, _get(PSA, 9427652, False), PSA_HASH)
    verified(psa, PSA_HASH)
    print("CDC PSA · US public domain · OK")
    english, transcript = CACHE / "psa-en.webm", CACHE / "psa-en.txt"
    if not english.exists():
        _save(english, _get(CDC_VIDEO, 7808206, False), CDC_HASH)
    if not transcript.exists():
        _save(transcript, _english_reference(), CDC_TEXT_HASH)
    verified(english, CDC_HASH)
    verified(transcript, CDC_TEXT_HASH)
    print("CDC · Antivirals · US public domain · OK")
    address, subtitles = CACHE / "address.webm", CACHE / "address.txt"
    if not address.exists():
        _save(address, _get(ADDRESS, 12083603, False), ADDRESS_HASH)
    if not subtitles.exists():
        _save(subtitles, _address_reference(), ADDRESS_TEXT_HASH)
    verified(address, ADDRESS_HASH)
    verified(subtitles, ADDRESS_TEXT_HASH)
    print("Weekly Address · 2015-07-25 · Wikimedia Commons · OK")
    for n, (name, size, video_hash, csv_hash) in SAMPLES.items():
        video = CACHE / f"vlr-{n}.mp4"
        csv = video.with_suffix(".csv")
        if not (video.exists() and csv.exists()):
            buf = _get(VLR.format(n), size + 16384, True)
            _save(video, _entry(buf, name + ".mp4", size), video_hash)
            _save(csv, _entry(buf, name + ".csv", 4096), csv_hash)
        sample(n)
        sample(n, "csv")
        print(f"VLR · CC BY 4.0 · {name} · OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Các mẫu kiểm thử và nguồn được ghi trong THIRD_PARTY_NOTICES.md.")
    parser.add_argument("--download", required=True, action="store_true",
                        help="Tải có chủ đích 9 mẫu thử công khai còn thiếu, khoảng 34 MB.")
    parser.parse_args()
    obtain()
