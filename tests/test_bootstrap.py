"""Only exercise launcher components. This module never runs run.main or starts Qt."""
from importlib.metadata import distributions
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
import zipfile

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

import run
from scripts import bootstrap, native_build
from support import LocalTest


class BootstrapTests(LocalTest):
    def test_command_reenters_correct_interpreter_without_starting_application(self):
        command = run.command()
        self.assertEqual(command[0], sys.executable)
        for flag in ("-I", "-S", "-B", "utf8", "--isolated"):
            self.assertIn(flag, command)
        self.assertEqual(Path(command[-2]), run.ROOT / "run.py")
        probe = [*command[:-2], "-c", "import sys; print(sys.flags.isolated,sys.flags.no_site,sys.flags.utf8_mode)"]
        self.assertEqual(subprocess.check_output(probe, text=True).strip(), "1 1 1")
        with patch.object(run.sys, "version_info", (3, 13)), patch("run.shutil.which", return_value=None):
            with self.assertRaises(RuntimeError):
                run.command()

    def test_offline_ready_and_dependencies(self):
        with patch("scripts.bootstrap.subprocess.run", side_effect=AssertionError("No installation")):
            site = bootstrap.prepare(False)
            wheel_paths = bootstrap._locked_wheels(False)
        self.assertTrue(bootstrap.ready(site))
        self.assertFalse(any(site.rglob("*.exe")))
        packages = {canonicalize_name(d.name): d for d in distributions(path=[str(site)])}
        self.assertEqual(len(wheel_paths), len(packages))
        for dist in packages.values():
            for raw in dist.requires or ():
                dependency = Requirement(raw)
                if dependency.marker is None or dependency.marker.evaluate():
                    actual = packages[canonicalize_name(dependency.name)]
                    self.assertIn(actual.version, dependency.specifier, (dist.name, raw, actual.version))

    def test_zip_rejects_traversal_and_omits_commands(self):
        wheel = self.tmp / "a.whl"
        names = ["bin/test.exe", "s.cmd", "test.bat", "startup.pth", "test.data/stuff"]
        with zipfile.ZipFile(wheel, "w") as archive:
            for name in names:
                archive.writestr(name, b"")
            archive.writestr("pkg/__init__.py", "X = 42")
        dest = self.tmp / "lib"
        bootstrap._extract(wheel, dest)
        self.assertTrue((dest / "pkg/__init__.py").is_file())
        self.assertFalse(any((dest / name).exists() for name in names))
        for name in ("../../escape", "A:/absolute", "/etc/file", r"..\unsafe"):
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr(name, "")
            with self.assertRaises(ValueError):
                bootstrap._extract(wheel, dest)

    def test_partial_cache_download_requests_only_missing_hash(self):
        wheels, lock = self.tmp / "wheels", self.tmp / "requires.txt"
        wheels.mkdir()
        first = wheels / "a.whl"
        first.write_bytes(b"first")
        other = self.tmp / "b.whl"
        other.write_bytes(b"second")
        good = f"a==1 --hash=sha256:{bootstrap.checksum(first)}"
        missing = f"b==2 --hash=sha256:{bootstrap.checksum(other)}"
        lock.write_text(good + "\n" + missing + "\n", "ascii")
        (wheels / "b.whl").write_bytes(b"damaged")

        def resolve(args, check):
            self.assertTrue(check)
            self.assertIn("--require-hashes", args)
            self.assertEqual(Path(args[args.index("-r") + 1]).read_text("ascii").strip(), missing)
            output = Path(args[args.index("-d") + 1]) / "b.whl"
            output.write_bytes(other.read_bytes())

        with patch.multiple(bootstrap, CACHE=self.tmp, LOCK=lock, WHEELS=wheels):
            with self.assertRaises(RuntimeError):
                bootstrap._locked_wheels(False)
            with patch("scripts.bootstrap.subprocess.run", side_effect=resolve):
                self.assertEqual(len(bootstrap._locked_wheels(True)), 2)
        self.assertEqual(bootstrap.checksum(wheels / "b.whl"), bootstrap.checksum(other))
        self.assertFalse(list(self.tmp.glob("download-*")))

    @unittest.skipUnless(os.environ.get("LIPVISION_REBUILD") == "1", "Use --rebuild for a full local rebuild")
    def test_rebuild_offline_from_wheels_and_cpp_in_private_directory(self):
        # No pip, system changes, executable link step or call to the desktop launcher.
        cache = self.tmp / ".work"
        cache.mkdir()
        with patch.multiple(bootstrap, ROOT=self.tmp, CACHE=cache):
            with patch("scripts.bootstrap.subprocess.run", side_effect=AssertionError("must be offline")):
                site = bootstrap.prepare(False)
            self.assertTrue(bootstrap.ready(site))
        dll = cache / "test-native.dll"
        with patch.object(native_build, "library_path", return_value=dll):
            self.assertEqual(native_build.build(), dll)
        script = """
import sys, ctypes
from pathlib import Path
site = Path(sys.argv[1])
sys.path.insert(0, str(site))
from PySide6 import QtCore, QtWidgets
import av, numpy, cv2, mediapipe, torch, sentencepiece, onnxruntime, psutil
for module in (QtCore, QtWidgets, av, numpy, cv2, mediapipe, torch, sentencepiece, onnxruntime, psutil):
    assert Path(module.__file__).resolve().is_relative_to(site), module.__file__
assert 'CPUExecutionProvider' in onnxruntime.get_available_providers()
assert ctypes.CDLL(sys.argv[2]).lv_abi() == 1
"""
        subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", "-c", script,
                        str(site), str(dll)], check=True, timeout=180)
        self.assertFalse(any(cache.rglob("*.exe")))
