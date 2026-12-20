"""Run tests in the isolated wheel tree without launching the desktop application."""
from __future__ import annotations
import argparse
import os
from pathlib import Path
import sys
import unittest


def main():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from scripts.devtools import environment
    parser = argparse.ArgumentParser()
    parser.add_argument("--pattern", default="test_*.py")
    parser.add_argument("--video", type=Path, help="Optional public-domain test clip, verified by SHA-256")
    parser.add_argument("--render", action="store_true", help="Save offscreen Qt test captures under .work")
    parser.add_argument("--rebuild", action="store_true", help="Rebuild libraries in a temporary directory")
    args = parser.parse_args()
    environment()
    if args.video:
        os.environ["LIPVISION_TEST_VIDEO"] = str(args.video.resolve())
    if args.render:
        os.environ["LIPVISION_TEST_RENDER"] = "1"
    if args.rebuild:
        os.environ["LIPVISION_REBUILD"] = "1"
    os.chdir(root)
    suite = unittest.defaultTestLoader.discover(str(root / "tests"), pattern=args.pattern)
    if not suite.countTestCases():
        parser.error("No matching tests")
    return int(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())


if __name__ == "__main__":
    raise SystemExit(main())
