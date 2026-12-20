"""Build a private Python import tree from hash-locked Windows wheels, without launchers."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
from uuid import uuid4
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".work"
LOCK = ROOT / "requirements.txt"
WHEELS = CACHE / "wheels"


def checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _locked_wheels(download: bool) -> list[Path]:
    pins = {line.split("--hash=sha256:", 1)[1].strip(): line
            for line in LOCK.read_text("ascii").splitlines()
            if line.strip() and not line.startswith("#")}
    allowed = set(pins)
    WHEELS.mkdir(exist_ok=True, parents=True)
    files = {checksum(p): p for p in WHEELS.glob("*.whl") if p.is_file() and not p.is_symlink()}
    missing = allowed - files.keys()
    if missing and download:
        print("Đang tải thư viện Python đã khóa phiên bản vào dự án…", flush=True)
        # A separate directory avoids falling back to a damaged file in the cache.
        tmp = CACHE / ("download-" + uuid4().hex)
        tmp.mkdir()
        required = tmp / "required.txt"
        try:
            required.write_text("".join(pins[key] + "\n" for key in sorted(missing)), "ascii")
            subprocess.run([sys.executable, "-I", "-m", "pip", "--isolated",
                            "--disable-pip-version-check", "download", "--no-deps",
                            "--only-binary=:all:", "--require-hashes", "--no-cache-dir",
                            "--index-url", "https://pypi.org/simple", "-d", str(tmp), "-r", str(required)],
                           check=True)
            for path in tmp.glob("*.whl"):
                digest = checksum(path)
                if digest in allowed:
                    files[digest] = path.replace(WHEELS / path.name)
        finally:
            required.unlink(missing_ok=True)
            if not any(tmp.iterdir()):
                tmp.rmdir()
        missing = allowed - files.keys()
    if missing:
        raise RuntimeError(f"Thiếu {len(missing)} wheel hợp lệ. Kiểm tra mạng hoặc bộ nhớ đệm .work/wheels.")
    return [files[key] for key in sorted(allowed)]


def _extract(wheel: Path, target: Path) -> None:
    # The locked wheels use the root layout. Ignore manuals, entry points and Qt tools.
    with zipfile.ZipFile(wheel) as archive:
        for entry in archive.infolist():
            name = PurePosixPath(entry.filename)
            if name.is_absolute() or ".." in name.parts or ":" in entry.filename or "\\" in entry.filename:
                raise ValueError(f"Đường dẫn không hợp lệ trong {wheel.name}")
            if (entry.is_dir() or name.suffix.lower() in {".exe", ".bat", ".cmd", ".pth"}
                    or name.parts[0].endswith(".data")):
                continue
            dest = target.joinpath(*name.parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(entry) as src, dest.open("xb") as out:
                shutil.copyfileobj(src, out, 256 * 1024)


def ready(site: Path) -> bool:
    marker = site / ".complete"
    if (site.is_symlink() or site.is_junction() or not marker.is_file()
            or marker.stat().st_size != 64 or marker.read_bytes() != checksum(LOCK).encode("ascii")):
        return False
    return all((site / name).is_file() for name in (
        "PySide6/QtCore.pyd", "PySide6/Qt6Widgets.dll", "PySide6/plugins/platforms/qwindows.dll",
        "onnxruntime/__init__.py", "onnxruntime/capi/onnxruntime_pybind11_state.pyd", "av/__init__.py",
        "numpy/__init__.py", "cv2/cv2.pyd", "mediapipe/__init__.py", "mediapipe/tasks/c/libmediapipe.dll",
        "psutil/__init__.py", "torch/__init__.py", "torch/lib/torch_cpu.dll", "sentencepiece/__init__.py"))


def prepare(download: bool = True) -> Path:
    if sys.version_info[:2] != (3, 12) or sys.platform != "win32" or sys.maxsize < 2**32:
        raise RuntimeError("Bộ thư viện này cần Python 3.12 x64 trên Windows.")
    site = CACHE / ("lib-" + checksum(LOCK)[:16])
    if any(path.is_symlink() or path.is_junction() for path in (CACHE, WHEELS, site)):
        raise RuntimeError("Không dùng liên kết thay cho bộ nhớ đệm của dự án.")
    if not ready(site):
        wheels = _locked_wheels(download)
        print("Đang chuẩn bị môi trường riêng của LIPVISION…", flush=True)
        # Use the project folder's inherited ACL, also after the atomic rename on Windows.
        staged = CACHE / ("stage-" + uuid4().hex)
        staged.mkdir()
        try:
            for wheel in wheels:
                _extract(wheel, staged)
            (staged / ".complete").write_text(checksum(LOCK), "ascii")
            if not ready(staged):
                raise RuntimeError("Bộ thư viện không đầy đủ.")
            if site.exists() and not ready(site):
                # Keep an interrupted/modified environment for inspection.
                site.rename(CACHE / ("old-" + staged.name))
            try:
                staged.rename(site)
            except FileExistsError:
                if not ready(site):
                    raise
        finally:
            if (staged.is_dir() and staged.resolve() == staged
                    and staged.parent == ROOT / ".work" and staged.name.startswith("stage-")):
                shutil.rmtree(staged)
    return site


def cache_bytecode() -> None:
    # A new interpreter is spawned per recording. Keep Python's import cache local
    # to the project, including cached stdlib modules, without writing to the host.
    target = CACHE / "pyc"
    if target.resolve() == target:
        sys.pycache_prefix = str(target)
        sys.dont_write_bytecode = False


def activate(site: Path) -> None:
    cache_bytecode()
    sys.path[:0] = [str(ROOT / "python"), str(site)]
    os.environ["MPLCONFIGDIR"] = str(CACHE / "matplotlib")
    os.environ["MPLBACKEND"] = "Agg"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["QT_PLUGIN_PATH"] = str(site / "PySide6" / "plugins")
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = str(site / "PySide6" / "plugins" / "platforms")
