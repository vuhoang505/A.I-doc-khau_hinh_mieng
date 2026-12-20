"""CTC search, re-timing, fallback and end-to-end short visual sequences."""
from __future__ import annotations

from itertools import product
from dataclasses import replace
import math
import multiprocessing as mp
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from lipvision import short_ctc
from lipvision.recognition import adapter_for
from lipvision.registry import Catalogue, EN_ID, VI_ID, ModelError
from scripts.benchmark import errors
from scripts.evaluate_short import padded, read_segments, reference, source, track
from scripts.short_samples import cases, media
from support import require_models


class CTCTests(unittest.TestCase):
    def test_context_scores_only_verified_candidates_and_preserves_silence(self):
        blank = np.tile(np.log([.9999, .00004, .00003, .00003]), (9, 1))
        self.assertEqual(short_ctc.contextual(blank, str, self.fail), ("", None, ()))
        logp = np.log([[.03, .5, .46, .01]])
        vocab = ["", "one", "two", ""]

        def context(options):
            return [-.1 if seq == (2,) else -.6 for seq in options]

        word, score, alternatives = short_ctc.contextual(logp, lambda i: vocab[i[0]], context)
        self.assertEqual(word, "two")
        self.assertAlmostEqual(score, (math.log(.46) - .1) / (2 * math.sqrt(2)))
        self.assertEqual(alternatives, ("one",))
        with self.assertRaises(ModelError):
            short_ctc.contextual(logp, str, lambda options: [float("nan")] * len(options))

    def test_context_cannot_replace_decisive_visual_alignment_or_pause(self):
        vocab = ["", "one", "two", ""]
        def prefer_second(options):
            return [-.1 if seq == (2,) else -7 for seq in options]

        visual = np.log([[.10, .70, .19, .01]])
        word, score, alternatives = short_ctc.contextual(visual, lambda seq: vocab[seq[0]], prefer_second)
        self.assertEqual((word, alternatives), ("one", ()))
        self.assertAlmostEqual(score, (math.log(.7) - 7) / (2 * math.sqrt(2)))
        pause = np.log([[.4, .33, .26, .01]])
        self.assertEqual(short_ctc.contextual(pause, str, self.fail), ("", None, ()))

    def test_context_handles_different_lengths_and_eos(self):
        from lipvision.so17 import Decoder, EOS

        class Trace:
            def __init__(self):
                self.steps = []
                self.selections = []

            def step(self, ids, position):
                self.steps.append(ids)
                return np.array([[-(k + position) / 100 for k in range(EOS + 1)] for _ in ids])

            def select(self, rows):
                self.selections.append(rows)

        scorer = Trace()
        actual = Decoder.score_candidates(scorer, [(1,), (), (2, 4), (3, 2, 5)])
        self.assertEqual(scorer.steps, [[EOS], [1, 2, 3], [4, 2], [5]])
        self.assertEqual(scorer.selections, [[0, 0, 0], [1, 2], [1]])
        expected = [-sum(k + pos for pos, k in enumerate(seq + (EOS,))) / 100
                    for seq in [(1,), (), (2, 4), (3, 2, 5)]]
        np.testing.assert_allclose(actual, expected)

    def test_forward_and_prefix_match_every_small_path(self):
        # The final vocabulary column is EOS. It is not a valid CTC speech label.
        rng = np.random.default_rng(27)
        for length in range(1, 6):
            p = rng.dirichlet([1.5, 1.2, 1, .1], size=length)
            logp = np.log(p)
            exact = {}
            for path in product(range(3), repeat=length):
                sequence = tuple(k for t, k in enumerate(path) if k and (not t or k != path[t - 1]))
                probability = math.prod(float(p[i, k]) for i, k in enumerate(path))
                exact[sequence] = exact.get(sequence, 0) + probability
            keys = list(exact)
            values = short_ctc.alignment_scores(logp, keys)
            np.testing.assert_allclose(np.exp(values), list(exact.values()), rtol=1e-11)
            best = short_ctc.prefixes(logp, width=32)
            self.assertEqual(best, sorted(keys, key=exact.get, reverse=True)[:32])

    def test_repeated_tokens_require_intervening_blank(self):
        samples = np.log(np.array([[.01, .98, .01], [.02, .97, .01]]))
        self.assertEqual(short_ctc.alignment_scores(samples, [(1, 1)])[0], -math.inf)
        self.assertEqual(short_ctc.prefixes(samples)[0], (1,))
        blank = np.array([np.log([.98, .01, .01])])
        self.assertEqual(short_ctc.prefixes(np.vstack([samples, blank, samples]))[0], (1, 1))

    def test_marginalize_strings_and_do_not_print_unknown_markers(self):
        row = np.log([[.21, .2, .19, .17, .1, .12, .01]])
        for special in ("<unk>", "⁇", "'", "word\x00", "a\ufffd"):
            vocab = ("", "a", "a", "b", special, "c", "")
            results = dict(short_ctc.rank([row], lambda seq: vocab[seq[0]]))
            self.assertEqual(set(results), {"a", "b", "c", ""})
            self.assertAlmostEqual(math.exp(results["a"]), .39)
            self.assertAlmostEqual(math.exp(results[""]), .21)
        alt = np.log([[.75, .05, .05, .05, .04, .04, .02]])
        two = dict(short_ctc.rank([row, alt], lambda seq: vocab[seq[0]]))
        self.assertAlmostEqual(math.exp(two["a"]), (.39 + .1) / 2)

    def test_no_extra_inference_or_text_on_clear_silence(self):
        frames = np.zeros((12, 88, 88), np.uint8)
        primary = np.tile(np.log([.999, .0009, .0001]), (12, 1))
        self.assertEqual(short_ctc.decode(frames, primary, self.fail, str), ("", None, ()))
        for view in (np.empty((0, 10)), np.full((4, 4), np.nan), np.zeros((90, 20)), np.zeros((3, 2))):
            with self.assertRaises(ModelError):
                short_ctc.prefixes(view)

    def test_unique_cadences_and_score_shape_guards(self):
        calls = []
        frames = np.arange(8)
        primary = np.tile(np.log([.6, .25, .15]), (8, 1))

        def predict(view):
            calls.append(len(view))
            self.assertEqual(view[0], 0)
            self.assertEqual(view[-1], 7)
            self.assertTrue(set(view) <= set(frames))
            return np.tile(primary[0], (len(view), 1))

        short_ctc.decode(frames, primary, predict, str)
        self.assertEqual(calls, [16, 10, 12])
        with self.assertRaises(ModelError):
            short_ctc.decode(frames, primary, lambda _: primary, str)
        with self.assertRaises(ModelError):
            short_ctc.decode(frames[:7], primary, predict, str)
        with self.assertRaises(ModelError):
            short_ctc.rank([primary, np.zeros((10, 5))], str)

    def test_gpu_failure_in_additional_view_retries_whole_sequence(self):
        model = adapter_for(Catalogue().require(EN_ID), "gpu")
        model._gpu = True
        frames = np.zeros((10, 88, 88), np.uint8)
        base = np.tile(np.log([.65, .3, .05]), (10, 1))
        cpu = np.tile(np.log([.999, .0009, .0001]), (10, 1))
        model.tokens = ["<blank>", "a", "<eos>"]

        def switch(gpu):
            self.assertFalse(gpu)
            model._gpu = False
            model.backend = "CPU"

        with (patch.object(model, "load"), patch.object(model, "_session", side_effect=switch),
              patch.object(model, "_infer", side_effect=[base, RuntimeError(), cpu]) as infer):
            result = model.recognize(frames)
            self.assertIs(infer.call_args_list[0].args[0], infer.call_args_list[2].args[0])
        self.assertEqual(result.backend, "CPU")
        self.assertEqual(result.text, "")
        self.assertEqual(result.alternatives, ())
        self.assertEqual(result.score_kind, "ctc_sequence_logp")


class ShortVideoTests(unittest.TestCase):
    def run_live_frames(self, key, model_id, language, *, manual):
        from lipvision.engine import Pipeline
        from lipvision.settings import Settings
        from lipvision.subtitles import Cue
        from lipvision.transport import Control, Latest, Request

        require_models(model_id)
        case = next(c for c in cases() if c["key"] == key)
        try:
            frames = list(source(case))
        except FileNotFoundError:
            self.skipTest("Optional short research fixture missing")
        request = Request("live", Settings(language=language, model=model_id))
        context = mp.get_context("spawn")
        control = Control(context, request)
        events = []
        pipeline = Pipeline(request, control, Latest(context),
                            lambda event, **data: events.append((event, data)))
        pipeline.reader = SimpleNamespace(fps=25, skipped=0, queue=SimpleNamespace(stats=(0, 0)))
        with (patch("cv2.VideoCapture", side_effect=AssertionError("Physical camera forbidden")),
              patch("lipvision.engine.Camera", side_effect=AssertionError("Physical camera forbidden"))):
            try:
                pipeline.initialize()
                for i, frame in enumerate(frames if manual else padded(frames)):
                    if manual and i == len(frames) - 1:
                        control.boundary.value += 1
                    pipeline._process(frame)
                self.assertGreater(pipeline.segmenter.last_end, 0)
                if manual:
                    self.assertFalse(pipeline.segmenter.samples)
                    for i in range(1, 32):
                        pipeline._process(replace(frame, media_ms=frame.media_ms + i * 40))
                    control.boundary.value += 1
                    pipeline._process(replace(frame, media_ms=frame.media_ms + 1300))
                pipeline._flush()
            finally:
                pipeline.close()
        self.assertFalse(control.camera.value)
        self.assertFalse([d for e, d in events if e == "model_error"])
        self.assertEqual([d["submitted"] for e, d in events if e == "boundary"], [True, False] if manual else [])
        cues = [Cue(**d["cue"]) for e, d in events if e == "result" and d["cue"]]
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0].model, model_id)
        if manual:
            self.assertTrue(cues[0].alternatives)
        self.assertEqual(errors(reference(case), cues[0].text)["word_edits"], 0)

    def test_manual_end_delivers_exactly_one_cue_then_stillness(self):
        self.run_live_frames("V8", VI_ID, "vi", manual=True)

    def test_english_automatic_endpoint_on_live_branch(self):
        self.run_live_frames("F04-09", EN_ID, "en", manual=False)

    def test_vietnamese_automatic_endpoint_on_live_branch(self):
        self.run_live_frames("V8", VI_ID, "vi", manual=False)

    def check_clip(self, key, model_id):
        require_models(model_id)
        case = next(c for c in cases() if c["key"] == key)
        try:
            media(case)
        except FileNotFoundError:
            self.skipTest("Optional short research fixture missing")
        records = track(case, 15, False)
        model = adapter_for(Catalogue().require(model_id), "cpu")
        self.addCleanup(model.release)
        predictions = read_segments(records, model, True)
        self.assertEqual(len(predictions), 1)
        kind = "ctc_context_score" if model_id == VI_ID else "ctc_sequence_logp"
        self.assertEqual(predictions[0].score_kind, kind)
        self.assertTrue(math.isfinite(predictions[0].score))
        self.assertEqual(errors(reference(case), predictions[0].text)["word_edits"], 0)

    def test_vietnamese_short_coarticulated_opening(self):
        self.check_clip("V8", VI_ID)

    def test_english_isolated_word(self):
        self.check_clip("F04-09", EN_ID)
