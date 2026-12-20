"""Compile a shared library directly. Never link an application executable."""
from __future__ import annotations
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ["cpp/src/core.cpp", "cpp/src/vision.cpp"]
INPUTS = [*SOURCES, "cpp/include/lipvision.h", "scripts/native_build.py"]


def compiler() -> Path:
    if os.getenv("CXX"):
        candidates = [os.environ["CXX"]]
    elif sys.platform == "win32":
        candidates = ["cl.exe", "g++.exe", r"C:\msys64\ucrt64\bin\g++.exe",
                      r"C:\msys64\mingw64\bin\g++.exe", "clang++.exe"]
    else:
        candidates = ["c++", "g++", "clang++"]
    for name in candidates:
        found = shutil.which(name)
        if found and Path(found).resolve().parent != ROOT:
            return Path(found).resolve()
    raise RuntimeError("Cần bộ biên dịch C++20. Kiểm tra MSYS2 UCRT64, Developer Prompt MSVC hoặc CXX.")


def library_path() -> Path:
    key = hashlib.sha256()
    for filename in INPUTS:
        key.update((ROOT / filename).read_bytes())
    ext = ".dll" if os.name == "nt" else ".dylib" if sys.platform == "darwin" else ".so"
    return ROOT / ".work" / "native" / ("lipvision-" + key.hexdigest()[:16] + ext)


def build() -> Path:
    target = library_path()
    if target.is_file():
        return target
    tool = compiler()
    target.parent.mkdir(parents=True, exist_ok=True)
    token = uuid4().hex
    staged = target.with_name("core-" + token + target.suffix)
    # Relative names work even with older Windows toolchains and a Unicode project path.
    output = str(staged.relative_to(ROOT))
    if tool.name.lower() in {"cl", "cl.exe", "clang-cl.exe"}:
        args = ["/nologo", "/LD", "/O2", "/EHsc", "/std:c++20", "/utf-8", "/W4", "/Icpp/include",
                "/Fo.work\\native\\", *SOURCES, "/link", "/OUT:" + output, "mfplat.lib",
                "mf.lib", "mfuuid.lib", "ole32.lib"]
    else:
        args = ["-std=c++20", "-O3", "-Wall", "-Wextra", "-Wpedantic", "-shared",
                "-Icpp/include", *SOURCES, "-o", output]
        if os.name == "nt":
            args.extend(["-static", "-lmfplat", "-lmf", "-lmfuuid", "-lole32"])
        else:
            args.extend(["-fPIC", "-pthread", "-fvisibility=hidden"])
    env = os.environ.copy()
    env["PATH"] = str(tool.parent) + os.pathsep + env.get("PATH", "")
    print(f"Biên dịch thư viện C++20 với {tool.name}…", flush=True)
    try:
        subprocess.run([str(tool), *args], cwd=ROOT, env=env, check=True)
        try:
            staged.rename(target)
        except FileExistsError:
            if not target.is_file():
                raise
    finally:
        staged.unlink(missing_ok=True)
    return target


if __name__ == "__main__":
    print(build())
