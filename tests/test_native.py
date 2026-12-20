import gc
import threading
from time import perf_counter
import unittest

import numpy as np
import psutil

from lipvision.native import core, Frame, FrameQueue, MotionTracker, normalize, crop


def frame(i):
    return Frame(np.full((6, 8, 3), i % 256, np.uint8), 40.0 * i, perf_counter())


def geometry(opening=4.0):
    return np.array([[45, 55], [95, 55], [70, 85], [70, 110], [50, 110], [90, 110],
                     [70, 110 - opening / 2], [70, 110 + opening / 2]], dtype=float)


class NativeTests(unittest.TestCase):
    def test_abi_and_hardware(self):
        self.assertEqual(core().lv_abi(), 1)
        self.assertGreaterEqual(core().lv_threads(), 1)
        self.assertIn(core().lv_simd(), range(8))

    def test_drop_oldest_is_counted(self):
        queue = FrameQueue(2, 144)
        for i in range(21):
            self.assertTrue(queue.push(frame(i), True))
        self.assertEqual(queue.stats, (2, 19))
        self.assertEqual(queue.pop().media_ms, 760)
        self.assertEqual(queue.pop().rgb[0, 0, 0], 20)
        self.assertEqual(queue.stats, (0, 19))

    def test_producer_copy_and_reuse(self):
        queue = FrameQueue(1, 144)
        item = frame(17)
        queue.push(item)
        item.rgb[:] = 0
        view = queue.pop()
        self.assertEqual(view.rgb[0, 0, 0], 17)
        queue.push(frame(23))
        new = queue.pop()
        self.assertTrue(np.shares_memory(new.rgb, view.rgb))
        self.assertEqual(view.rgb[0, 0, 0], 23)

    def test_backpressure_and_release(self):
        queue = FrameQueue(1, 144)
        self.assertIsNone(queue.pop())
        queue.push(frame(1))
        self.assertFalse(queue.push(frame(2)))
        queue.close()
        queue.close()
        self.assertEqual(queue.pop().media_ms, 40)
        with self.assertRaises(EOFError):
            queue.pop()
        with self.assertRaises(EOFError):
            queue.push(frame(3))

    def test_queue_limits(self):
        for slots, size in ((0, 100), (1, -1), (33, 100), (3, 2**30)):
            with self.assertRaises(ValueError):
                FrameQueue(slots, size)
        q = FrameQueue(1, 143)
        with self.assertRaises(ValueError):
            q.push(frame(0))
        with self.assertRaises(ValueError):
            q.push(Frame(np.empty((3, 3), np.uint8), 0, 0))

    def test_thread_order_and_payload(self):
        queue = FrameQueue(3, 144)
        count = 2500

        def produce():
            try:
                for i in range(count):
                    item = frame(i)
                    while not queue.push(item):
                        pass
            finally:
                queue.close()

        thread = threading.Thread(target=produce, daemon=True)
        thread.start()
        seen = 0
        try:
            while True:
                f = queue.pop()
                if f is None:
                    continue
                self.assertEqual(f.media_ms, seen * 40)
                self.assertTrue(np.all(f.rgb == seen % 256))
                seen += 1
        except EOFError:
            pass
        thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(seen, count)
        self.assertEqual(queue.stats, (0, 0))

    def test_native_memory_bounded(self):
        proc = psutil.Process()
        sample = Frame(np.zeros((360, 640, 3), np.uint8), 0, 0)
        q = FrameQueue(3, sample.rgb.nbytes)
        for _ in range(16):
            q.push(sample)
            q.pop()
        before = proc.memory_info().rss
        for i in range(2500):
            sample.media_ms = i * 40
            q.push(sample, True)
            if i % 3 == 0:
                q.pop()
        self.assertLessEqual(q.stats[0], 3)
        self.assertGreater(q.stats[1], 0)
        gc.collect()
        self.assertLess(proc.memory_info().rss - before, 16 * 1024**2)

    def test_motion_derivatives_and_reset(self):
        tracker = MotionTracker()
        first = tracker.measure(geometry(4), 0)
        self.assertAlmostEqual(first.width, 40)
        self.assertAlmostEqual(first.ratio, 0.1)
        self.assertIsNone(first.velocity)
        second = tracker.measure(geometry(8) + [1.0, 10], 100)
        self.assertAlmostEqual(second.velocity, 1)
        self.assertIsNone(second.acceleration)
        self.assertAlmostEqual(second.jitter, 0)
        third = tracker.measure(geometry(8), 200)
        self.assertAlmostEqual(third.acceleration, -10)
        self.assertIsNone(tracker.measure(geometry(), 500).velocity)
        tracker.reset()
        self.assertIsNone(tracker.measure(geometry(), 540).jitter)

    def test_pose_rotation_invariance(self):
        tracker = MotionTracker()
        tracker.measure(geometry(), 0)
        angle = np.pi / 6
        matrix = np.array([[np.cos(angle), np.sin(angle)], [-np.sin(angle), np.cos(angle)]])
        result = tracker.measure(geometry() @ matrix * 1.7, 40)
        self.assertAlmostEqual(result.ratio, 0.1)
        self.assertAlmostEqual(result.roll, 30)
        self.assertAlmostEqual(result.jitter, 0)

    def test_nonfinite_and_invalid_landmarks(self):
        for xy in (np.zeros((4, 2)), np.zeros((8, 2)), geometry() * np.nan):
            with self.assertRaises(ValueError):
                MotionTracker().measure(xy, 0)
        with self.assertRaises(ValueError):
            MotionTracker().measure(geometry(), -1)

    def test_patch_center_and_outside(self):
        rgb = np.zeros((180, 150, 3), np.uint8)
        rgb[109:112, 69:72, 0] = 255
        patch, coverage = crop(rgb, geometry()[:4])
        self.assertEqual(patch[44, 44], 76)
        self.assertEqual(coverage, 1)
        out, coverage = crop(rgb, geometry()[:4] - 500)
        self.assertEqual(coverage, 0)
        self.assertFalse(out.any())
        with self.assertRaises(ValueError):
            crop(rgb, np.zeros((4, 2)))

    def test_normalization_native_vs_reference(self):
        x = np.arange(5 * 88 * 88, dtype=np.uint8).reshape(-1, 88, 88)
        out = normalize(x[:, ::-1])
        np.testing.assert_allclose(out[0, 0], (x[:, ::-1] / 255.0 - 0.421) / 0.165, atol=1e-6)
        self.assertEqual(out.dtype, np.float32)
        self.assertEqual(out.shape, (1, 1, 5, 88, 88))
        for bad in (x.astype(float), x[:0], x[0], np.empty((501, 88, 88), np.uint8)):
            with self.assertRaises(ValueError):
                normalize(bad)
