"""Offline checks of model provenance, score math, provider selection and recovery."""
from dataclasses import replace
import hashlib
import itertools
import json
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

from lipvision.beam import empty_state, extensions, Hypothesis, search
from lipvision.recognition import CPU, DML, AutoAvsrCTC, adapter_for, ctc
from lipvision.registry import (Asset, Catalogue, DEFAULT_ID, EN_ID, VI_ID, FACE, MODELS, ModelError,
                                read_manifest, _SecureRedirect)
from lipvision.so17 import VietLip
from support import LocalTest


def digest(content):
    return hashlib.sha256(content).hexdigest()


def package(tmp):
    """Tiny deliberately non-executable test package, never sent to an inference session."""
    root = tmp / "models"
    (root / "manifests").mkdir(parents=True)
    data = json.loads((MODELS / "manifests" / f"{EN_ID}.json").read_bytes())
    data["id"] = "unit"
    data["tokens"] = 4
    source = tmp / "input"
    source.mkdir()
    for obj, payload in zip(data["files"], (b"not a network", b'["<blank>","a","b","<eos>"]')):
        obj["size"] = len(payload)
        obj["sha256"] = digest(payload)
        (source / obj["name"]).write_bytes(payload)
    path = root / "manifests" / "unit.json"
    path.write_text(json.dumps(data), "utf-8")
    return Catalogue(root), source / data["files"][0]["name"]


class RegistryTests(LocalTest):
    def test_offline_catalogue(self):
        with patch("socket.socket.connect", side_effect=AssertionError("unexpected connection")):
            catalogue = Catalogue()
            self.assertFalse(catalogue.errors)
            self.assertEqual(DEFAULT_ID, VI_ID)
            vi, en = catalogue.require(VI_ID, "vi"), catalogue.require(EN_ID, "en")
            self.assertIsInstance(adapter_for(vi), VietLip)
            self.assertIsInstance(adapter_for(en), AutoAvsrCTC)
            self.assertEqual(vi.size, 973830837)
            self.assertEqual(en.size, 203436164)
            for key, language in ((VI_ID, "en"), (EN_ID, "vi"), ("missing", "vi")):
                with self.assertRaises(ModelError):
                    catalogue.require(key, language)
            with self.assertRaises(ModelError):
                adapter_for(replace(en, adapter="unregistered"))
            for model in (vi, en):
                with self.assertRaises(ModelError):
                    adapter_for(model, preference="wrong")

    def test_unsafe_names_and_asset_types(self):
        for name in ("..", ".hidden", "../test", "a/b", "a:b", "COM3", "a.", ""):
            with self.assertRaises(ModelError):
                Asset(name, 128, "0" * 64)
        for size in (-1, True, 0, 2**32):
            with self.assertRaises(ModelError):
                Asset("test.bin", size, "a" * 64)
        with self.assertRaises(ModelError):
            Asset("test.bin", 1, "XYZ")

    def test_manifest_failures_do_not_hide_good_models(self):
        catalogue, _ = package(self.tmp)
        root = catalogue.root / "manifests"
        (root / "broken.json").write_text("{}", "utf-8")
        (root / "huge.json").write_text(" " * 16385, "utf-8")
        (root / "unknown.json").write_text('{"files":null}', "utf-8")
        (root / "empty.json").write_bytes(b"\xff")
        updated = Catalogue(catalogue.root)
        self.assertEqual(len(updated.errors), 4)
        self.assertEqual(list(updated.models), ["unit"])

    def test_unknown_pickle_and_altered_vocab_refused(self):
        vi = MODELS / "manifests" / f"{VI_ID}.json"
        target = self.tmp / vi.name
        for i in (0, 1, 2):
            data = json.loads(vi.read_bytes())
            data["files"][i]["sha256"] = "0" * 64
            target.write_text(json.dumps(data), "utf-8")
            with self.assertRaises(ModelError):
                read_manifest(target)
        cat, selected = package(self.tmp)
        with self.assertRaises(ModelError):
            cat.import_weights("unit", selected.rename(selected.with_suffix(".pt")))
        with self.assertRaises(ModelError):
            cat.download("unit")

    def test_redirection_policy(self):
        for bad in ("http://github.com/a", "https://github.com.fake/a", "https://evil.test/",
                    "file:///C:/test", "https://huggingface.co:444/q", "https://bad@github.com/q"):
            with self.assertRaises(ModelError):
                _SecureRedirect().redirect_request(None, None, 302, "", {}, bad)

    def test_official_english_assets_cannot_be_relabelled_or_substituted(self):
        source = MODELS / "manifests" / f"{EN_ID}.json"
        target = self.tmp / source.name
        for field in ("language", "sha256", "tokens"):
            data = json.loads(source.read_bytes())
            if field == "sha256":
                data["files"][0][field] = "1" * 64
            else:
                data[field] = "vi" if field == "language" else 3000
            target.write_text(json.dumps(data), "utf-8")
            with self.assertRaises(ModelError):
                read_manifest(target)

    def test_import_and_corruption(self):
        cat, selected = package(self.tmp)
        model = cat.require("unit")
        with self.assertRaises(ModelError):
            model.check(cat.root)
        status = []
        cat.import_weights("unit", selected, lambda size, total: status.append((size, total)))
        self.assertEqual(status[-1], (model.size, model.size))
        self.assertIn("SHA-256", model.status(cat.root, True))
        file, vocab = model.check(cat.root)
        vocab.write_bytes(b"!" * vocab.stat().st_size)
        model.check(cat.root, False)
        with self.assertRaisesRegex(ModelError, "SHA-256"):
            model.check(cat.root)
        file.write_bytes(b"short")
        with self.assertRaises(ModelError):
            model.check(cat.root, False)

    def test_failed_import_keeps_all_old_files(self):
        cat, selected = package(self.tmp)
        model = cat.require("unit")
        cat.import_weights("unit", selected)
        before = [file.read_bytes() for file in model.check(cat.root)]
        vocab = selected.with_name("tokens.json")
        for bad in (b"x", b"*" * vocab.stat().st_size, b"?" * 500):
            vocab.write_bytes(bad)
            with self.assertRaises(ModelError):
                cat.import_weights("unit", selected)
            self.assertEqual(before, [file.read_bytes() for file in model.check(cat.root)])
            self.assertFalse(list(cat.root.rglob("*.part")))
        vocab.unlink()
        with self.assertRaises(FileNotFoundError):
            cat.import_weights("unit", selected)
        self.assertFalse(list(cat.root.rglob("*.part")))

    def test_cancel_import_no_partial_files(self):
        def cancel(*_):
            raise InterruptedError
        cat, selected = package(self.tmp)
        with self.assertRaises(InterruptedError):
            cat.import_weights("unit", selected, cancel)
        self.assertFalse(list((cat.root / "unit").iterdir()))

    def test_missing_network_preserves_model(self):
        cat = Catalogue()
        cat.root = self.tmp
        with patch("lipvision.registry._source", side_effect=ConnectionError):
            with self.assertRaises(ConnectionError):
                cat.download("face")
        with self.assertRaises(ModelError):
            FACE.check(self.tmp)
        self.assertFalse(list(self.tmp.rglob("*.part")))

    def test_local_face_model_import(self):
        if not (MODELS / FACE.name).is_file():
            self.skipTest("No local Face Landmarker")
        cat = Catalogue(self.tmp)
        cat.import_weights("face", MODELS / FACE.name)
        self.assertEqual(FACE.check(self.tmp).stat().st_size, FACE.size)
        damaged = self.tmp / "broken.task"
        damaged.write_bytes(b"bad")
        with self.assertRaises(ModelError):
            cat.import_weights("face", damaged)
        FACE.check(self.tmp)


class DecoderTests(unittest.TestCase):
    tokens = ["<blank>", "▁x", "y", "<eos>"]

    def test_ctc_blank_repeats_eos(self):
        ids = [0, 1, 1, 0, 1, 2, 2, 3, 0]
        matrix = np.full((len(ids), 4), -10.0)
        matrix[np.arange(len(ids)), ids] = -np.arange(len(ids))
        text, score = ctc(matrix, self.tokens)
        self.assertEqual(text, "x xy")
        self.assertAlmostEqual(score, (-1 - 4 - 5) / 3)
        self.assertEqual(ctc(np.zeros((4, 4)), self.tokens), ("", None))

    def test_bad_logp(self):
        for matrix in (np.zeros((1, 1, 4)), np.zeros((0, 4)), np.zeros((3, 5)),
                       np.full((4, 4), np.nan), np.zeros((501, 4))):
            with self.assertRaises(ModelError):
                ctc(matrix, self.tokens)
        vi = adapter_for(Catalogue().require(VI_ID))
        for matrix in (np.zeros((0, 2002)), np.zeros((25, 2003))):
            with self.assertRaises(ModelError):
                vi.decode(matrix)
        with self.assertRaises(ModelError):
            vi.text([2001])
        with self.assertRaises(ModelError):
            search(np.full((5, 4), np.inf), None)

    def test_ctc_prefix_matches_exhaustive_paths(self):
        prob = np.array([[.15, .25, .60], [.1, .6, .3], [.05, .5, .45], [.3, .4, .3]])
        logp = np.log(prob)
        exact = {}
        for path in itertools.product(range(3), repeat=len(prob)):
            target = tuple(k for k, _ in itertools.groupby(path) if k)
            exact[target] = exact.get(target, 0) + np.prod(prob[np.arange(len(prob)), path])
        parents = [Hypothesis((), 0, 0, empty_state(logp))]
        for _ in range(4):
            children = []
            for parent in parents:
                scores, states = extensions(logp, parent, np.array([1, 2]))
                for j, id_ in enumerate((1, 2)):
                    pieces = parent.pieces + (id_,)
                    total = sum(p for tokens, p in exact.items() if tokens[:len(pieces)] == pieces)
                    self.assertAlmostEqual(np.exp(scores[j]), total)
                    self.assertAlmostEqual(np.exp(states[j, -1]).sum(), exact.get(pieces, 0))
                    children.append(Hypothesis(pieces, 0, 0, states[j]))
            parents = children

    def test_beam_terminates_and_caches(self):
        class Scores:
            def __init__(self):
                self.selections = []

            def step(self, ids, step):
                probs = [.001, .98, .01, .009] if step == 0 else [.001, .003, .006, .99]
                return np.log(np.tile(probs, (len(ids), 1)))

            def select(self, indices):
                self.selections.append(indices)

        decoder = Scores()
        pieces, score = search(np.log([[.1, .85, .04, .01], [.8, .1, .08, .02]]), decoder)
        self.assertEqual(pieces, (1,))
        self.assertLess(score, 0)
        self.assertTrue(decoder.selections)


class ProviderTests(LocalTest):
    def setUp(self):
        super().setUp()
        cat, source = package(self.tmp)
        cat.import_weights("unit", source)
        self.net = AutoAvsrCTC(cat.require("unit"), "gpu1", cat.root, short_phrases=False)

    def test_fallback_without_gpu(self):
        with patch.object(self.net, "available", return_value=(CPU,)), patch.object(self.net, "_session") as new:
            self.net.load()
            new.assert_called_once_with(False)
            self.assertIn("CPU", self.net.notice)

    def test_gpu_setup_failure(self):
        with patch.object(self.net, "available", return_value=(CPU, DML)), \
                patch.object(self.net, "_session", side_effect=[OSError, None]) as new:
            self.net.load()
            self.assertEqual([call.args for call in new.call_args_list], [(True,), (False,)])
            self.assertIn("CPU", self.net.notice)

    def test_gpu_inference_failure_reuses_input(self):
        self.net.session = MagicMock()
        self.net._gpu = True

        def switch(gpu):
            self.assertFalse(gpu)
            self.net._gpu = gpu
            self.net.backend = "CPU"

        with patch.object(self.net, "_session", side_effect=switch), \
                patch.object(self.net, "_run", side_effect=[RuntimeError, ("", None)]) as run:
            result = self.net.recognize(np.zeros((12, 88, 88), np.uint8))
            self.assertIs(run.call_args_list[0].args[0], run.call_args_list[1].args[0])
            self.assertEqual(result.backend, "CPU")
            self.assertIsNone(result.score)
            self.assertIn("CPU", self.net.notice)
        self.net.release()
        self.assertIsNone(self.net.session)

    def test_invalid_graph_and_vocab(self):
        with patch.object(self.net, "available", return_value=()):
            with self.assertRaisesRegex(ModelError, "CPUExecutionProvider"):
                self.net.load()
        fake = MagicMock()
        fake.get_inputs.return_value = [SimpleNamespace(name="audio")]
        fake.get_outputs.return_value = [SimpleNamespace(name="log_probs")]
        with patch("onnxruntime.InferenceSession", return_value=fake):
            with self.assertRaisesRegex(ModelError, "tensor"):
                self.net.load()
        _, vocab = self.net.model.check(self.net.root)
        payload = b'["a","b","c","d"]'
        vocab.write_bytes(payload)
        new_asset = Asset(vocab.name, len(payload), digest(payload))
        self.net.model = replace(self.net.model, files=(self.net.model.files[0], new_asset))
        with self.assertRaisesRegex(ModelError, "token"):
            self.net.load()

    def test_missing_runtime(self):
        from lipvision.recognition import providers
        with patch.dict("sys.modules", {"onnxruntime": None}):
            self.assertEqual(providers(), ())
        with patch("lipvision.so17.find_spec", return_value=None):
            self.assertFalse(adapter_for(Catalogue().require(VI_ID)).available())
