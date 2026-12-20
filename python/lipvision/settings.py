"""Validated settings. No automatic recording, analytics or history."""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields
import json
from pathlib import Path
import os
import re
import tempfile

from .registry import ROOT, DEFAULT_ID, local_file

STATE = ROOT / ".runtime"
CONFIG = STATE / "settings.json"
RESOLUTIONS = ("640×480", "1280×720", "1920×1080")
FPS = (15, 25, 30, 60)
QUALITY = {"low": "Tiết kiệm", "balanced": "Cân bằng", "high": "Chi tiết"}
DECODERS = {"ctc": "CTC · nhanh", "beam": "CTC + ngữ cảnh · 3 nhánh"}
BACKENDS = {"auto": "Tự động · ưu tiên CPU", "cpu": "CPU", "gpu": "GPU · DirectML 0",
            "gpu1": "GPU · DirectML 1"}
THEMES = {"dark": "Tối", "light": "Sáng"}
LANGUAGES = {"vi": "Tiếng Việt", "en": "Tiếng Anh"}


def atomic_text(path: Path, text: str) -> None:
    path = local_file(path, must_exist=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", prefix=".lv-",
                                     dir=path.parent, delete=False) as file:
        tmp = Path(file.name)
        try:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        except Exception:
            file.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


@dataclass(frozen=True, slots=True)
class Settings:
    camera: int = 0
    resolution: str = "1280×720"
    fps: int = 30
    quality: str = "balanced"
    model: str = DEFAULT_ID
    language: str = "vi"
    backend: str = "auto"
    decoder: str = "ctc"
    short_phrases: bool = True
    landmarks: bool = True
    chart: bool = True
    theme: str = "dark"
    folder: str = ""

    def __post_init__(self):
        if (type(self.camera) is not int or not 0 <= self.camera <= 31
                or type(self.fps) is not int or self.fps not in FPS
                or self.resolution not in RESOLUTIONS or self.quality not in QUALITY
                or self.backend not in BACKENDS or self.theme not in THEMES or self.decoder not in DECODERS
                or not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,47}", self.model)
                or not re.fullmatch(r"[a-z]{2,3}", self.language)
                or not all(type(flag) is bool for flag in (self.landmarks, self.chart, self.short_phrases))
                or not isinstance(self.folder, str) or len(self.folder) > 1024):
            raise ValueError("Thông số cấu hình không hợp lệ.")
        if self.folder:
            if not Path(self.folder).is_absolute():
                raise ValueError("Thư mục dữ liệu phải là đường dẫn đầy đủ.")
            local_file(self.folder, must_exist=False)

    @property
    def data_path(self) -> Path:
        return Path(self.folder) if self.folder else STATE / "data"

    @property
    def size(self) -> tuple[int, int]:
        width, height = self.resolution.split("×")
        return int(width), int(height)

    def save(self, path: Path = CONFIG) -> None:
        atomic_text(path, json.dumps(asdict(self), ensure_ascii=False, indent=2) + "\n")


def load(path: Path = CONFIG) -> tuple[Settings, str]:
    try:
        if not path.exists():
            return Settings(), ""
        if path.stat().st_size > 32768:
            raise ValueError
        data = json.loads(path.read_text("utf-8"))
        if not isinstance(data, dict):
            raise TypeError
        return Settings(**{k.name: data[k.name] for k in fields(Settings) if k.name in data}), ""
    except (OSError, TypeError, ValueError, RecursionError, RuntimeError):
        return Settings(), "Không đọc được cấu hình. Đang dùng giá trị mặc định."
