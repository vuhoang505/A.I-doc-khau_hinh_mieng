"""Camera error paths use a controlled capture object. Physical capture is never started."""
from dataclasses import replace
from time import perf_counter
import unittest
from unittest.mock import MagicMock

import cv2
import numpy as np

from lipvision.media import Camera, MediaError, Video, dimensions, _reject_external
from lipvision.native import Frame, Motion
from lipvision.sequence import Segmenter
from lipvision.tracking import Geometry, Observation, Tracker, LEFT_EYE, RIGHT_EYE
from support import LocalTest, require_clip, require_models, require_vlr


def patch_observation(moving=True, value=127):
    return Observation(1, "test", moving=moving, usable=True, crop=np.full((88, 88), value, np.uint8))


def points(opening=4.0):
    result = np.tile([130.0, 130.0], (478, 1))
    result[LEFT_EYE] = [102, 94]
    result[RIGHT_EYE] = [156, 94]
    result[1] = [129, 136]
    result[61] = [109, 158]
    result[291] = [149, 158]
    result[13] = [129, 158 - opening / 2]
    result[14] = [129, 158 + opening / 2]
    return result


def grid(ms=0):
    row, col = np.indices((256, 256))
    texture = (((row // 3 + col // 3) % 2) * 150 + 50).astype(np.uint8)
    return Frame(np.repeat(texture[:, :, None], 3, axis=2), ms, perf_counter())


class CameraTests(unittest.TestCase):
    def test_device_absent_and_lazy_open(self):
        capture = MagicMock()
        capture.isOpened.return_value = False
        factory = MagicMock(return_value=capture)
        device = Camera(2, (640, 480), 30, 640, factory)
        factory.assert_not_called()
        with self.assertRaises(MediaError):
            with device:
                self.fail("Should not open")
        factory.assert_called_once_with(2, cv2.CAP_MSMF)
        capture.release.assert_called_once()
        self.assertIsNone(device.capture)

    def test_disconnected_camera_is_released(self):
        capture = MagicMock()
        capture.isOpened.return_value = True
        pixels = np.zeros((60, 80, 3), np.uint8)
        pixels[:, :, 0] = 128
        capture.read.side_effect = [(False, None), (True, pixels), (True, pixels)] + [(False, None)] * 3
        with self.assertRaises(MediaError):
            with Camera(0, (640, 480), 25, 40, lambda *_: capture) as device:
                frames = device.frames()
                first = next(frames)
                self.assertEqual(first.media_ms, 0)
                self.assertEqual(first.rgb.shape, (30, 40, 3))
                np.testing.assert_array_equal(first.rgb[0, 0], [0, 0, 128])
                self.assertGreaterEqual(next(frames).media_ms, 0)
                next(frames)
        capture.release.assert_called_once()
        self.assertEqual(capture.set.call_count, 3)

    def test_reject_invalid_device_properties(self):
        for index, rate in [(-1, 25), (32, 30), (0, 1000)]:
            with self.assertRaises(MediaError):
                Camera(index, (640, 480), rate, 640, MagicMock())


class VideoTests(LocalTest):
    def test_sizing_and_bounds(self):
        self.assertEqual(dimensions(1080, 1920, 960), (540, 960))
        self.assertEqual(dimensions(320, 240, 960), (320, 240))
        for inputs in [(0, 40, 640), (8192, 8192, 1280), (100, 100, 8000), (9000, 32, 640)]:
            with self.assertRaises(MediaError):
                dimensions(*inputs)

    def test_empty_corrupt_unsupported_rejected(self):
        for name, data in (("tệp lỗi.mp4", b"broken" * 100), ("clip.mkv", b""),
                           ("list.m3u8", b"#EXTM3U\n" * 25)):
            path = self.tmp / name
            path.write_bytes(data)
            with self.assertRaises(MediaError):
                with Video(path) as source:
                    next(source.frames())
            path.unlink()  # Verify that the input handle is no longer in use.
        with self.assertRaises(MediaError):
            _reject_external("https://example.invalid/remote")
        with self.assertRaises(ValueError):
            Video("https://example.invalid/a.mp4")

    def test_mp4_without_audio_timestamps_and_sampling(self):
        with Video(require_vlr(6)) as source:
            self.assertEqual(len(source.container.streams.audio), 0)
            self.assertEqual(source.info.fps, 60)
            stamps = [item.media_ms for item in source.frames(sample_hz=25)]
            self.assertEqual(len(stamps) + source.skipped, 557)
            self.assertLessEqual(abs(len(stamps) - source.info.duration_ms / 40), 1)
            self.assertTrue(all(a < b for a, b in zip(stamps, stamps[1:])))
            self.assertAlmostEqual(stamps[0], 0)
            self.assertGreater(stamps[-1], 9200)

    def test_webm_visual_stream_only_and_seek(self):
        with Video(require_clip(), 640) as source:
            self.assertEqual(source.info.codec, "vp9")
            self.assertGreater(len(source.container.streams.audio), 0)
            audio = source.container.streams.audio[0].codec_context
            self.assertFalse(audio.is_open)
            end = next(source.frames(source.info.duration_ms, seek=True))
            self.assertLess(end.media_ms, source.info.duration_ms)
            self.assertLess(source.info.duration_ms - end.media_ms, 150)
            for ms in (0, 30150, 4070, 0, 59100):
                stream = source.frames(ms, seek=True)
                frame = next(stream)
                self.assertLess(abs(ms - frame.media_ms), 60)
                self.assertEqual(frame.rgb.shape, (360, 640, 3))
                self.assertTrue(frame.rgb.flags.c_contiguous)
                stream.close()
            self.assertFalse(audio.is_open)

    def test_disallow_bad_seek_and_rate(self):
        with Video(require_vlr()) as source:
            for value in (-1, float("inf"), float("nan")):
                with self.assertRaises(ValueError):
                    next(source.frames(start_ms=value))
            for value in (-1, 0, 121):
                with self.assertRaises(ValueError):
                    next(source.frames(sample_hz=value))


class GeometryTests(unittest.TestCase):
    def test_occluded_frame_does_not_trigger_speech_on_still_lips(self):
        geometry = Geometry()
        geometry.observe(grid(0), [points(2)])
        dark = grid(40)
        dark.rgb[:] = 5
        self.assertFalse(geometry.observe(dark, [points(16)]).usable)
        for i in range(2, 8):
            obs = geometry.observe(grid(i * 40), [points(2)])
            self.assertTrue(obs.usable)
            self.assertFalse(obs.moving)
        self.assertFalse(geometry.observe(grid(480), [points(16)]).moving)

    def test_new_speech_window_ignores_previous_word_and_keeps_alignment(self):
        geometry = Geometry()
        for i, opening in enumerate([1, 6, 10, 14]):
            obs = geometry.observe(grid(i * 40), [points(opening)])
        self.assertTrue(obs.moving)
        geometry.reset_activity()
        self.assertEqual(len(geometry.shapes), 4)
        for i, opening in enumerate([1.2, 2., 2.8, 1.2] * 3, start=4):
            obs = geometry.observe(grid(40 * i), [points(opening)])
            self.assertIsNotNone(obs.motion.velocity)
            self.assertFalse(obs.moving)

    def test_width_motion_and_brief_narrowing(self):
        geometry = Geometry()
        for i, width in enumerate([40., 39., 38., 32.]):
            points_now = points(4.)
            points_now[61, 0] = 129 - width / 2
            points_now[291, 0] = 129 + width / 2
            obs = geometry.observe(grid(i * 40), [points_now])
        self.assertTrue(obs.usable)
        self.assertTrue(obs.moving)
        self.assertAlmostEqual(obs.relative_width, 32 / 54)
        narrow = points(2.)
        narrow[61, 0], narrow[291, 0] = 121., 137.
        self.assertTrue(geometry.observe(grid(160), [narrow]).usable)
        for i in range(5, 12):
            obs = geometry.observe(grid(i * 40), [narrow])
        self.assertFalse(obs.usable)
        self.assertFalse(Geometry().observe(grid(0), [narrow]).usable)

    def test_motion_pose_and_discontinuity(self):
        g = Geometry()
        first = g.observe(grid(0), [points(3)], np.eye(4))
        self.assertTrue(first.usable)
        self.assertAlmostEqual(first.yaw, 0)
        self.assertAlmostEqual(first.pitch, 0)
        self.assertIsNone(first.motion.velocity)
        g.observe(grid(40), [points(4)])
        third = g.observe(grid(80), [points(12)])
        self.assertTrue(third.moving)
        self.assertIn("acceleration", third.metadata())
        self.assertNotIn("crop", third.metadata())
        reset = g.observe(grid(500), [points(3)])
        self.assertTrue(reset.boundary)
        self.assertFalse(reset.moving)
        self.assertIsNone(reset.motion.velocity)

    def test_multiple_faces_darkness_and_flat_mask(self):
        g = Geometry()
        self.assertFalse(g.observe(grid(), []).usable)
        multi = g.observe(grid(), [points(), points()])
        self.assertTrue(multi.boundary)
        self.assertEqual(multi.faces, 2)
        self.assertIsNone(multi.crop)
        for fill in (5, 252, 128):
            f = grid()
            f.rgb[:] = fill
            self.assertFalse(g.observe(f, [points()]).usable)
        mask = grid()
        mask.rgb[148:175] = 128
        result = g.observe(mask, [points()])
        self.assertFalse(result.usable)
        self.assertIn("che", result.quality)

    def test_poor_coverage_sideways_face_invalid_landmarks(self):
        g = Geometry()
        matrix = np.eye(4)
        matrix[2, 0] = -2.0
        self.assertFalse(g.observe(grid(), [points()], matrix).usable)
        self.assertFalse(g.observe(grid(), [points() - [0, 150]]).usable)
        self.assertFalse(g.observe(grid(), [points() / 4]).usable)
        self.assertFalse(g.observe(grid(), [np.zeros((478, 2))]).usable)
        self.assertFalse(g.observe(grid(), [points() * np.nan]).usable)

    def test_tracker_on_real_silent_video_and_occlusion(self):
        require_models()
        with Video(require_vlr()) as source:
            frame = next(source.frames(1000))
        tracker = Tracker("balanced", False)
        self.addCleanup(tracker.close)
        detected = tracker.process(frame)
        self.assertEqual(detected.faces, 1)
        self.assertTrue(detected.usable)
        self.assertEqual(detected.crop.shape, (88, 88))
        self.assertEqual(len(detected.points), 3)
        self.assertIsNotNone(detected.pitch)
        self.assertIsNotNone(detected.motion)
        tracker.reset()
        dim = tracker.process(replace(frame, rgb=frame.rgb // 10))
        self.assertFalse(dim.usable)
        tracker.reset()
        masked = frame.rgb.copy()
        masked[178:285, :] = 126
        self.assertFalse(tracker.process(replace(frame, rgb=masked)).usable)

    def test_tracker_on_two_views_and_no_face(self):
        require_models()
        with Video(require_vlr()) as source:
            frame = next(source.frames(1000))
        tracker = Tracker("balanced", False)
        self.addCleanup(tracker.close)
        double = np.concatenate([frame.rgb, frame.rgb], axis=1)
        result = tracker.process(replace(frame, rgb=double))
        self.assertEqual(result.faces, 2)
        self.assertFalse(result.usable)
        self.assertTrue(result.boundary)
        self.assertIsNone(result.crop)
        blank = tracker.process(replace(frame, rgb=np.zeros_like(frame.rgb)))
        self.assertEqual(blank.faces, 0)
        self.assertFalse(blank.usable)


class SequenceTests(unittest.TestCase):
    def test_keep_rapid_syllables_but_respect_count_and_motion_gates(self):
        for count, active, enabled, expected in ((8, 3, True, True), (8, 3, False, False),
                                                  (8, 2, True, False), (7, 7, True, False)):
            seq = Segmenter(short_phrases=enabled)
            for i in range(count):
                seq.feed(i * 40, patch_observation(i < active), 0)
            self.assertEqual(seq.flush() is not None, expected)

    def test_no_duplicate_if_motion_flag_lingers_after_cut(self):
        seq = Segmenter()
        motion = Motion(40., 4., .1, None, None, None, 0.)
        for i in range(15):
            seq.feed(i * 40, replace(patch_observation(i < 6), motion=motion), i)
        self.assertIsNone(seq.flush())

    def test_stable_open_camera_frames_do_not_drown_out_fast_onset(self):
        seq = Segmenter()
        ratios = [.24] * 6 + [.23, .25, .28, .26, .20, .11, .17, .22] + [.22] * 8
        for i, ratio in enumerate(ratios):
            motion = Motion(40., 40 * ratio, ratio, None, None, None, 0.)
            seq.feed(i * 40, replace(patch_observation(i >= 7, i), motion=motion, relative_width=.80), i)
        part = seq.flush()
        self.assertEqual((part.start_ms, part.end_ms), (200, 560))
        self.assertEqual(list(part.frames[:, 0, 0]), list(range(5, 14)))

    def test_gradual_closure_survives_rest_trimming_at_25_and_60_fps(self):
        for fps in (25, 60):
            seq = Segmenter()
            count = round(.8 * fps)
            ratios = [.03, .03, .03, .19, .28] + [.28 - .20*i/count for i in range(1, count + 1)]
            for i, ratio in enumerate(ratios + [.08] * 8):
                motion = Motion(40., ratio * 40, ratio, None, None, None, 0.)
                seq.feed(i * 1000 / fps, replace(patch_observation(True, i), motion=motion, relative_width=.8), i)
            part = seq.flush()
            self.assertGreaterEqual(part.end_ms, (len(ratios) - 1) * 1000 / fps)
            self.assertGreaterEqual(part.frames[-1, 0, 0], len(ratios) - 2)

    def test_steady_opening_and_closed_rest_have_different_padding(self):
        for start, expected in ((.25, 0), (.02, 9)):
            seq = Segmenter()
            for i, ratio in enumerate([start] * 10 + [.32, .4, .4, .32, .25, .1, .02] + [.02] * 8):
                motion = Motion(40., ratio * 40, ratio, None, None, None, 0.)
                seq.feed(i * 40, replace(patch_observation(10 <= i < 21, i), motion=motion), i)
            part = seq.flush()
            self.assertEqual(part.start_ms, expected * 40)
            self.assertEqual(part.end_ms, 800)
            self.assertEqual(int(part.frames[0, 0, 0]), expected)
            self.assertEqual(int(part.frames[-1, 0, 0]), 19)

    def test_no_words_from_static_or_short_motion(self):
        s = Segmenter()
        for i in range(400):
            self.assertIsNone(s.feed(i * 40, patch_observation(False), i))
            self.assertLessEqual(len(s.samples), 12)
        self.assertIsNone(s.flush())
        for i in range(6):
            s.feed(i * 40, patch_observation(), i)
        self.assertIsNone(s.flush())
        self.assertEqual(s.skipped, 1)

    def test_real_time_grid_and_eof(self):
        s = Segmenter(file_input=True)
        s.duration_ms = 5137
        for i in range(129):
            self.assertIsNone(s.feed(i * 40, patch_observation(value=i), i))
        seg = s.flush()
        self.assertEqual((seg.start_ms, seg.end_ms), (0, 5137))
        self.assertEqual(seg.acquired_s, 128)
        self.assertEqual(seg.frames.shape, (129, 88, 88))
        np.testing.assert_array_equal(seg.frames[:, 0, 0], np.arange(129))

    def test_silence_gap_and_multiple_faces_end_segments(self):
        s = Segmenter()
        for i in range(20):
            self.assertIsNone(s.feed(i * 40, patch_observation(), i))
        gap = s.feed(1200, patch_observation(), 1)
        self.assertEqual(gap.end_ms, 800)
        for i in range(1, 18):
            s.feed(1200 + 40 * i, patch_observation(), i)
        interrupted = s.feed(1920, Observation(2, "multiple", boundary=True), 2)
        self.assertEqual(interrupted.start_ms, 1200)
        self.assertEqual(interrupted.end_ms, 1920)
        for i in range(30):
            final = s.feed(2000 + 40 * i, patch_observation(i < 20), i)
        self.assertEqual(final.end_ms, 3200)
        self.assertIsNone(s.flush())

    def test_25hz_from_15fps_and_drop_sparse_input(self):
        s = Segmenter()
        for i in range(16):
            s.feed(i * 1000 / 15, patch_observation(), i)
        self.assertEqual(len(s.flush().frames), 26)
        for i in range(16):
            s.feed(1200 + i * 150, patch_observation(), i)
        self.assertIsNone(s.flush())
        self.assertEqual(s.skipped, 1)

    def test_continuous_live_and_video_are_bounded(self):
        for file_input, expected in ((False, 125), (True, 200)):
            s = Segmenter(file_input=file_input)
            segments = [seg for i in range(1000) if (
                seg := s.feed(40 * i, patch_observation(), i)) is not None]
            self.assertTrue(all(len(seg.frames) == expected for seg in segments))
            self.assertEqual(sum(len(seg.frames) for seg in segments), 1000)
            self.assertTrue(all(a.end_ms == b.start_ms for a, b in zip(segments, segments[1:])))
