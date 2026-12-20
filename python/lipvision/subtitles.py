"""Subtitles preserve raw model output independently of every edited field."""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from html import escape
import json
import math
from pathlib import Path
import re

from .registry import local_file
from .settings import atomic_text

FORMATS = ("txt", "srt", "vtt", "json")
MAX_CUES = 20_000
MAX_SNAPSHOT_BYTES = 16 * 1024**2
_MAX_TIME = 2_147_483_647


def timestamp(ms: int, separator: str = ".") -> str:
    h, rest = divmod(max(0, round(ms)), 3_600_000)
    m, rest = divmod(rest, 60_000)
    s, rem = divmod(rest, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{separator}{rem:03d}"


def parse_time(raw: str) -> int:
    match = re.fullmatch(r"(?:(\d{1,3}):)?([0-5]?\d):([0-5]\d)(?:[.,](\d{1,3}))?", raw.strip())
    if not match:
        raise ValueError("Nhập thời gian dạng giờ:phút:giây.mili giây hoặc phút:giây.")
    h, m, s, ms = match.groups()
    value = ((int(h or 0) * 60 + int(m)) * 60 + int(s)) * 1000 + int((ms or "0").ljust(3, "0"))
    if value > _MAX_TIME:
        raise ValueError("Mốc thời gian quá lớn.")
    return value


def _interval(start: int, end: int):
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= _MAX_TIME:
        raise ValueError("Mốc kết thúc phải lớn hơn mốc bắt đầu và cả hai phải hợp lệ.")


def _text(value: str) -> str:
    if (not isinstance(value, str) or "\x00" in value or len(value) > 8192
            or re.search(r"[\ud800-\udfff]", value)):
        raise ValueError("Nội dung phụ đề không hợp lệ hoặc quá dài.")
    value = "\n".join(line.strip() for line in value.splitlines() if line.strip())
    if not value:
        raise ValueError("Cần có nội dung phụ đề.")
    return value


@dataclass(frozen=True, slots=True)
class Cue:
    start_ms: int
    end_ms: int
    text: str
    original: str | None = None
    original_start_ms: int | None = None
    original_end_ms: int | None = None
    model: str | None = None
    language: str | None = None
    score: float | None = None
    score_kind: str | None = None
    alternatives: tuple[str, ...] = ()

    def __post_init__(self):
        _interval(self.start_ms, self.end_ms)
        object.__setattr__(self, "text", _text(self.text))
        if not isinstance(self.alternatives, (list, tuple)) or len(self.alternatives) > 2:
            raise ValueError("Tối đa hai phương án khác từ mô hình.")
        options = tuple(_text(option) for option in self.alternatives)
        object.__setattr__(self, "alternatives", options)
        if self.original is not None:
            _interval(self.original_start_ms, self.original_end_ms)
            object.__setattr__(self, "original", _text(self.original))
            if not all(isinstance(s, str) and 0 < len(s) <= 128 and s.isprintable() and s.strip()
                       for s in (self.model, self.language)):
                raise ValueError("Thiếu nguồn nhận diện.")
            if self.score_kind not in (None, "ctc_mean_logp_emitted", "ctc_sequence_logp",
                                        "ctc_context_score", "joint_log_score_per_token"):
                raise ValueError("Loại điểm không hợp lệ.")
            if options and (self.score_kind not in ("ctc_sequence_logp", "ctc_context_score") or self.score is None
                            or len({self.original, *options}) != 1 + len(options)):
                raise ValueError("Các phương án phải khác nhau và có nguồn giải mã câu ngắn.")
            if self.score is not None and (self.score_kind is None or type(self.score) not in (float, int)
                                           or not -1e308 <= self.score <= 1e308 or not math.isfinite(self.score)):
                raise ValueError("Điểm mô hình không hợp lệ.")
        elif options or any(x is not None for x in (self.original_start_ms, self.original_end_ms,
                                                     self.model, self.language, self.score, self.score_kind)):
            raise ValueError("Dòng nhập tay không có điểm mô hình.")

    @classmethod
    def predicted(cls, start: int, end: int, text: str, model: str, language: str, score: float | None,
                  score_kind: str = "ctc_mean_logp_emitted", alternatives: tuple[str, ...] = ()):
        return cls(start, end, text, text, start, end, model, language, score, score_kind, alternatives)

    @property
    def edited(self) -> bool:
        return self.original is not None and (
            self.text, self.start_ms, self.end_ms) != (
            self.original, self.original_start_ms, self.original_end_ms)

    @property
    def needs_review(self) -> bool:
        """Highlight competing or weak short reads. This is not a confidence estimate."""
        if self.original is None or self.edited:
            return False
        if self.alternatives:
            return True
        threshold = {"ctc_context_score": -1.5, "ctc_sequence_logp": math.log(.10)}.get(self.score_kind)
        return threshold is not None and (self.score is None or self.score < threshold)

    @property
    def source(self) -> str:
        if self.original is None:
            return "Nhập tay"
        return "Đã sửa" if self.edited else "Mô hình"

    def edit(self, start_ms: int, end_ms: int, text: str) -> Cue:
        return replace(self, start_ms=start_ms, end_ms=end_ms, text=text)

    def restore(self) -> Cue:
        if self.original is None:
            return self
        return self.edit(self.original_start_ms, self.original_end_ms, self.original)

    def record(self) -> dict:
        return {**asdict(self), "edited": self.edited, "source": self.source}


def ordered(cues: list[Cue]) -> list[Cue]:
    return sorted(cues, key=lambda cue: (cue.start_ms, cue.end_ms))


def check_snapshot(cues: list[Cue], content: str) -> None:
    if not 1 <= len(cues) <= MAX_CUES or len(content.encode("utf-8")) > MAX_SNAPSHOT_BYTES:
        raise ValueError("Một bản lưu cần từ 1 đến 20.000 đoạn và tối đa 16 MiB. "
                         "Có thể xuất toàn bộ lời bằng TXT, SRT hoặc VTT.")


def decode_rows(rows: object) -> list[Cue]:
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_CUES:
        raise ValueError("Số đoạn không hợp lệ.")
    result = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Dòng phụ đề không hợp lệ.")
        result.append(Cue(**{k: v for k, v in row.items() if k not in {"edited", "source"}}))
    return ordered(result)


def render(cues: list[Cue], fmt: str) -> str:
    cues = ordered(cues)
    if fmt == "txt":
        return "\n".join(c.text for c in cues) + ("\n" if cues else "")
    if fmt == "json":
        data = {"format": "lipvision/1",
                "cues": [c.record() for c in cues]}
        content = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
        check_snapshot(cues, content)
        return content
    if fmt not in ("srt", "vtt"):
        raise ValueError("Chỉ hỗ trợ TXT, SRT, VTT và JSON.")
    is_srt = fmt == "srt"
    sep = "," if is_srt else "."
    lines = [] if is_srt else ["WEBVTT", ""]
    for i, cue in enumerate(cues, start=1):
        if is_srt:
            lines.append(str(i))
        lines.append(f"{timestamp(cue.start_ms, sep)} --> {timestamp(cue.end_ms, sep)}")
        lines.extend([escape(cue.text, quote=False), ""])
    return "\n".join(lines) + "\n"


def export(path: Path, cues: list[Cue]) -> None:
    if not cues:
        raise ValueError("Chưa có phụ đề để xuất.")
    target = local_file(path, must_exist=False)
    fmt = target.suffix[1:].lower()
    atomic_text(target, render(cues, fmt))


def read_snapshot(path: Path) -> list[Cue]:
    """Read plain data only. Ignore display-only labels and derive them from the editable fields."""
    local = local_file(path)
    if local.suffix.lower() != ".json" or local.stat().st_size > MAX_SNAPSHOT_BYTES:
        raise ValueError("Chọn tệp JSON của LIPVISION, tối đa 16 MiB.")
    try:
        payload = json.loads(local.read_text("utf-8-sig"))
        if not isinstance(payload, dict) or payload.get("format") != "lipvision/1":
            raise ValueError
        return decode_rows(payload["cues"])
    except (TypeError, ValueError, KeyError, OverflowError, RecursionError) as exc:
        raise ValueError("Tệp phụ đề hỏng, rỗng, quá 20.000 dòng hoặc khác định dạng lipvision/1.") from exc
