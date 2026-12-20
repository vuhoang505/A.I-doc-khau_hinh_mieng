"""Private dependencies for test processes. Importing this never starts the desktop app."""
from pathlib import Path
import sys
import os

ROOT = Path(__file__).resolve().parents[1]


def environment():
    sys.path.insert(0, str(ROOT))
    from scripts.bootstrap import activate, prepare
    from scripts.native_build import build
    activate(prepare())
    os.environ["LIPVISION_NATIVE"] = str(build())
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
