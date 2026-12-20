from __future__ import annotations

import os
from pathlib import Path
import shutil
import unittest
from uuid import uuid4

from lipvision.registry import ROOT, Catalogue, FACE, MODELS
from scripts.samples import PSA_HASH, sample, verified

PSA = Path(os.environ.get("LIPVISION_TEST_VIDEO", ROOT / ".work/psa.webm"))


def require_clip():
    if not PSA.is_file():
        raise unittest.SkipTest("Optional public-domain video missing")
    return verified(PSA, PSA_HASH)


def require_vlr(index=4):
    try:
        return sample(index)
    except FileNotFoundError:
        raise unittest.SkipTest("Optional VLR sample missing") from None


def require_models(*ids):
    if not (MODELS / FACE.name).is_file():
        raise unittest.SkipTest("Missing landmark weights")
    for key in ids:
        model = Catalogue().require(key)
        if not (MODELS / key / model.files[0].name).is_file():
            raise unittest.SkipTest(f"Missing weights for {key}")
        model.check(full=False)


class LocalTest(unittest.TestCase):
    def setUp(self):
        directory = ROOT / ".work" / ("tests-" + uuid4().hex)
        if not directory.resolve().is_relative_to(ROOT):
            raise RuntimeError("Invalid temporary directory")
        directory.mkdir()
        self.tmp = directory
        self.addCleanup(self.cleanup_owned)

    def cleanup_owned(self):
        path = self.tmp
        if path.resolve() == path and path.parent == ROOT / ".work" and path.name.startswith("tests-"):
            shutil.rmtree(path)
