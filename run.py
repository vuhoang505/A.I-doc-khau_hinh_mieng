"""One source entry point. No installation, activation or system PATH edits required."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def command():
    supported = sys.version_info[:2] == (3, 12) and sys.maxsize > 2**32
    if not supported:
        launcher = shutil.which("py")
        if not launcher:
            raise RuntimeError("Cần CPython 3.12 x64 có pip.")
        runtime = [launcher, "-3.12-64"]
    else:
        runtime = [sys.executable]
    return [*runtime, "-I", "-S", "-B", "-X", "utf8", str(ROOT / "run.py"), "--isolated"]


def main():
    if os.name != "nt":
        raise RuntimeError("Bộ thư viện đã khóa dành cho Windows x64.")
    if not (sys.flags.isolated and sys.flags.no_site and sys.flags.utf8_mode
            and sys.version_info[:2] == (3, 12) and sys.maxsize > 2**32):
        if "--isolated" in sys.argv:
            raise RuntimeError("Không chọn được CPython 3.12 x64. Kiểm tra Python Launcher.")
        return subprocess.call(command(), cwd=ROOT)
    sys.path.insert(0, str(ROOT))
    from scripts.bootstrap import activate, prepare
    from scripts.native_build import build
    activate(prepare())
    os.environ["LIPVISION_NATIVE"] = str(build())
    from lipvision.registry import Catalogue, FACE, MODELS
    if not (MODELS / FACE.name).exists() and not (ROOT / ".work/face-attempted").exists():
        print("Tải bộ điểm mốc từ Google (~3,8 MB)…", flush=True)
        try:
            Catalogue().download("face")
        except Exception as exc:
            print(f"Chưa tải được bộ điểm mốc. Có thể thử lại trong Kho mô hình. {exc}", file=sys.stderr)
        (ROOT / ".work/face-attempted").touch()
    from lipvision.ui.window import desktop
    return desktop()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ImportError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"LIPVISION · {exc}", file=sys.stderr)
        raise SystemExit(1)
