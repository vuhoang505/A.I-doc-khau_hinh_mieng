"""A local, data-only catalogue. A file selected in the UI cannot add executable adapters."""
from __future__ import annotations

from dataclasses import dataclass
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from typing import BinaryIO, Callable
from urllib.parse import urlparse
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "models"
MOTION_ONLY = "motion"
EN_ID = "auto-avsr-en"
VI_ID = "vietlip-so17"
DEFAULT_ID = VI_ID
_EN_DIGESTS = ("da02d72ee472eb3d7d50f7dd309bfe81973acb4cac8bb770dd86aa97872f195b",
               "97f0f20cfebadaf51f7cdb9e7a26835fa0fbd6a956701434e899a4f9934d979c")
SO17_HASH = "cddfb8c79f1db9d66695c0b1b7e2d98837187c600668a8aee3ccdd5b58981ecc"
SO17_DIGESTS = (SO17_HASH, "6b8c7e138d86282217fad89d7e2be9452a90d398a4e034d9d390586c145e499b",
                "90b0875aa114daad969c70d48589db7bfb49da548ea4d0f86bd07dab0514dfda")
_VI_URL = "https://github.com/ntthienphuc/Vietlip/releases/download/vietlip-1.10.5-so17/SO_seed17.pt"
_VI_VOCAB = ("https://raw.githubusercontent.com/ntthienphuc/Vietlip/"
             "bd853c7497630b17f1dff8df9e92d9b54124099b/server/assets/tokenizers/")
Progress = Callable[[int, int], None]
_REPO = ("https://huggingface.co/eschmechel/auto-avsr-lrs3-vsr-int8-onnx/"
         "resolve/9359b251b8d9b8e2d63bada99013bb92eee3b087/")
_FACE_URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
             "face_landmarker/float16/1/face_landmarker.task")
_SAFE_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,97}")


class ModelError(RuntimeError):
    """Readable, recoverable model error."""


def local_file(path: str | Path, *, must_exist: bool = True) -> Path:
    raw = str(path)
    if not raw.strip() or "\0" in raw or raw.replace("\\", "/").startswith("//"):
        raise ValueError("Chỉ chấp nhận đường dẫn tệp cục bộ.")
    original = Path(raw).expanduser()
    if (":" in raw[len(original.drive):] or (original.drive and not original.is_absolute())
            or any(Path(part).is_reserved() for part in original.parts)):
        raise ValueError("Đường dẫn không hợp lệ.")
    if os.name == "nt" and ctypes.windll.kernel32.GetDriveTypeW(original.absolute().anchor) == 4:
        raise ValueError("Không hỗ trợ ổ mạng.")
    result = original.resolve()
    if str(result).replace("\\", "/").startswith("//"):
        raise ValueError("Không hỗ trợ ổ mạng.")
    if must_exist and not result.is_file():
        raise FileNotFoundError(f"Không thấy tệp {original.name}.")
    return result


@dataclass(frozen=True)
class Asset:
    name: str
    size: int
    sha256: str

    def __post_init__(self):
        if (not isinstance(self.name, str) or not _SAFE_NAME.fullmatch(self.name)
                or Path(self.name).is_reserved() or self.name.endswith(".")
                or type(self.size) is not int or not 1 <= self.size <= 1024**3
                or not isinstance(self.sha256, str) or not re.fullmatch("[a-f0-9]{64}", self.sha256)):
            raise ModelError("Mô tả tệp mô hình không hợp lệ.")

    def check(self, directory: Path, full: bool = True) -> Path:
        path = directory / self.name
        if path.is_symlink() or not path.is_file():
            raise ModelError(f"Thiếu {self.name}. Mở Kho mô hình để nhập hoặc tải.")
        if path.stat().st_size != self.size:
            raise ModelError(f"Sai dung lượng {self.name}. Hãy kiểm tra nguồn.")
        if full:
            with path.open("rb") as file:
                if hashlib.file_digest(file, "sha256").hexdigest() != self.sha256:
                    raise ModelError(f"SHA-256 không khớp với {self.name}. Từ chối nạp.")
        return path


FACE = Asset("face_landmarker.task", 3758596,
             "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff")


@dataclass(frozen=True)
class Model:
    id: str
    name: str
    adapter: str
    language: str
    license: str
    source: str
    tokens: int
    files: tuple[Asset, ...]

    @property
    def size(self) -> int:
        return sum(asset.size for asset in self.files)

    @property
    def runtime(self) -> str:
        if self.adapter == "vietlip_so17":
            return "PyTorch · CPU · FP32"
        return "ONNX Runtime · CPU / DirectML"

    def check(self, root: Path = MODELS, full: bool = True) -> tuple[Path, ...]:
        directory = root / self.id
        if directory.resolve() != root.resolve() / self.id or root.is_symlink() or root.is_junction():
            raise ModelError("Thư mục trọng số không thuộc kho cục bộ.")
        return tuple(file.check(directory, full) for file in self.files)

    def status(self, root: Path = MODELS, full: bool = False) -> str:
        try:
            self.check(root, full)
        except (OSError, ModelError) as exc:
            return str(exc)
        return "Đúng SHA-256" if full else "Đủ tệp · chưa kiểm SHA-256"


def read_manifest(path: Path) -> Model:
    if path.is_symlink() or path.stat().st_size > 16384:
        raise ModelError("Manifest quá lớn hoặc là liên kết.")
    try:
        spec = json.loads(path.read_text("utf-8"))
        spec["files"] = tuple(Asset(**item) for item in spec["files"])
        model = Model(**spec)
        if not (model.id == path.stem and re.fullmatch("[a-z0-9][a-z0-9-]{1,47}", model.id)
                and model.id not in {MOTION_ONLY, "face", "manifests"} and not Path(model.id).is_reserved()
                and all(isinstance(s, str) and 1 <= len(s) <= 256
                        for s in (model.name, model.license, model.source))
                and model.source.startswith("https://")
                and re.fullmatch("[a-z]{2,3}", model.language)
                and type(model.tokens) is int and 3 <= model.tokens <= 65536):
            raise ModelError("Thông tin mô hình không hợp lệ.")
        if model.id == EN_ID:
            if not (model.adapter == "auto_avsr_ctc_v1" and model.tokens == 5049 and model.language == "en"
                    and [a.name for a in model.files] == ["lipread_ctc.int8.onnx", "tokens.json"]
                    and tuple(a.sha256 for a in model.files) == _EN_DIGESTS
                    and [a.size for a in model.files] == [203357712, 78452]):
                raise ModelError("Chỉ chấp nhận bộ Auto-AVSR tiếng Anh đúng bản đã xác minh.")
        elif model.adapter == "vietlip_so17":
            if not (model.id == VI_ID and model.language == "vi" and model.tokens == 2002
                    and [a.name for a in model.files] == ["SO_seed17.pt", "vi.model", "vi_units.txt"]
                    and tuple(a.sha256 for a in model.files) == SO17_DIGESTS
                    and model.files[0].size == 973779255
                    and model.files[1].size == 29678 and model.files[2].size == 21904):
                raise ModelError("Chỉ chấp nhận bộ SO17 đúng bản đã xác minh.")
        elif not (model.adapter == "auto_avsr_ctc_v1" and model.id != VI_ID
                  and len(model.files) == 2 and model.files[0].name.endswith(".onnx")
                  and model.files[1].name == "tokens.json" and model.files[1].size <= 8 * 1024**2):
            raise ModelError("Manifest không đúng hợp đồng Auto-AVSR CTC v1.")
        return model
    except (KeyError, TypeError, ValueError, RecursionError) as exc:
        raise ModelError("Không đọc được manifest mô hình.") from exc


class Catalogue:
    def __init__(self, root: Path = MODELS):
        self.root = root
        self.models: dict[str, Model] = {}
        self.errors: list[str] = []
        for path in sorted((root / "manifests").glob("*.json")):
            try:
                model = read_manifest(path)
            except (ModelError, OSError) as exc:
                self.errors.append(f"{path.name} · {exc}")
            else:
                self.models[model.id] = model

    def require(self, key: str, language: str | None = None) -> Model:
        if key not in self.models:
            raise ModelError("Mô hình chưa đăng ký.")
        model = self.models[key]
        if language and model.language != language:
            raise ModelError(f"Mô hình chỉ hỗ trợ {model.language.upper()}. Không hỗ trợ {language.upper()}.")
        return model

    def import_weights(self, key: str, selected: Path, progress: Progress | None = None):
        """Only copy the registered assets after checking all files before replacing any."""
        path = local_file(selected)
        if key == "face":
            if path.suffix.lower() != ".task":
                raise ModelError("Cần tệp MediaPipe Face Landmarker dạng .task.")
            _install(self.root, "", (FACE,), (path,), progress)
            return
        model = self.require(key)
        if path.suffix.lower() != Path(model.files[0].name).suffix:
            raise ModelError("Chọn đúng định dạng trọng số đã đăng ký.")
        files = (path, *(path.with_name(a.name) for a in model.files[1:]))
        _install(self.root, model.id, model.files, files, progress)

    def download(self, key: str, progress: Progress | None = None) -> None:
        if key == "face":
            _install(self.root, "", (FACE,), (_FACE_URL,), progress)
        elif key == EN_ID:
            model = self.require(key)
            _install(self.root, key, model.files, tuple(_REPO + a.name for a in model.files), progress)
        elif key == VI_ID:
            model = self.require(key)
            _install(self.root, key, model.files, (_VI_URL, _VI_VOCAB+"vi.model",
                                                   _VI_VOCAB+"vi_units.txt"), progress)
        else:
            raise ModelError("Mô hình này chỉ hỗ trợ nhập tệp cục bộ.")


class _SecureRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        dest = urlparse(newurl)
        host = dest.hostname or ""
        if (dest.scheme != "https" or dest.port not in (None, 443) or dest.username is not None
                or not (host in {"huggingface.co", "storage.googleapis.com", "github.com",
                                 "raw.githubusercontent.com", "release-assets.githubusercontent.com",
                                 "objects.githubusercontent.com"}
                        or host.endswith((".huggingface.co", ".hf.co")))):
            raise ModelError("Chuyển hướng bị từ chối. Chỉ tải từ nguồn HTTPS đã biết.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _source(location: Path | str) -> BinaryIO:
    if isinstance(location, Path):
        return local_file(location).open("rb")
    request = urllib.request.Request(location, headers={"User-Agent": "Lipvision/0.1"})
    return urllib.request.build_opener(_SecureRedirect()).open(request, timeout=30)


def _install(root: Path, subdir: str, assets: tuple[Asset, ...],
             locations: tuple[Path | str, ...], progress: Progress | None):
    folder = root / subdir
    if root.is_symlink() or root.is_junction() or folder.resolve() != root.resolve() / subdir:
        raise ModelError("Thư mục mô hình không an toàn.")
    folder.mkdir(parents=True, exist_ok=True)
    total, completed = sum(a.size for a in assets), 0
    staged: list[tuple[Path, Path]] = []
    try:
        for asset, location in zip(assets, locations, strict=True):
            digest = hashlib.sha256()
            size = 0
            with _source(location) as src, tempfile.NamedTemporaryFile(
                dir=folder, suffix=".part", delete=False
            ) as tmp:
                staged.append((Path(tmp.name), folder / asset.name))
                while chunk := src.read(256 * 1024):
                    size += len(chunk)
                    if size > asset.size:
                        raise ModelError(f"Tệp {asset.name} vượt dung lượng đăng ký.")
                    digest.update(chunk)
                    tmp.write(chunk)
                    if progress:
                        progress(completed + size, total)
            if size != asset.size or digest.hexdigest() != asset.sha256:
                raise ModelError(f"Sai dung lượng hoặc SHA-256 của {asset.name}. Giữ nguyên bản cũ.")
            completed += size
        for tmp, dest in staged:
            tmp.replace(dest)
    finally:
        for tmp, _ in staged:
            tmp.unlink(missing_ok=True)
