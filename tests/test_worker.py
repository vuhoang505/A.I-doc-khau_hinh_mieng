"""Worker isolation and data transfer. These tests start no Qt event loop or physical device."""
from dataclasses import replace
import multiprocessing as mp
from threading import Thread
from time import monotonic, sleep
import unittest
from unittest.mock import MagicMock, patch

import numpy as np
import psutil

from lipvision.engine import Emitter, Reader, Pipeline
from lipvision.registry import EN_ID, MOTION_ONLY, VI_ID
from lipvision.settings import Settings
from lipvision.subtitles import Cue
from lipvision.transport import Control, Latest, Mailbox, Request, Task
from support import LocalTest, require_clip, require_models, require_vlr

CONTEXT = mp.get_context("spawn")
MOTION = Settings(model=MOTION_ONLY)


def _preview_owner(path, report):
    # A disposable owner and a paused, video-only worker for the parent crash test.
    task = Task(Request("preview", MOTION, path, paused=True))
    try:
        deadline = monotonic() + 30
        while monotonic() < deadline and not task.closed:
            task.poll()
            if task.frames.read() is not None:
                report.value = task.process.pid
                while report.value > 0 and monotonic() < deadline:
                    sleep(.02)
                return
            sleep(.015)
        report.value = -1
    finally:
        task.close()


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.req = Request("live", MOTION)
        self.ctrl = Control(CONTEXT, self.req)

    def test_reject_bad_requests_and_bound_seek(self):
        for kind, filename in [("unknown", ""), ("live", "x"), ("preview", ""), ("verify", "x")]:
            with self.assertRaises(ValueError):
                Request(kind, MOTION, filename)
        for speed in (-1, 0, .95, 40, float("nan")):
            with self.assertRaises(ValueError):
                replace(self.req, speed=speed)
        self.ctrl.seek(-40)
        self.assertEqual(self.ctrl.seek_ms.value, 0)
        self.ctrl.seek(2**48)
        self.assertEqual(self.ctrl.seek_ms.value, 2**31 - 1)
        self.assertEqual(self.ctrl.revision.value, 2)

    def test_preview_overwrites_and_copies(self):
        frames = Latest(CONTEXT)
        image = np.full((10, 12, 3), 20, np.uint8)
        crop = np.full((88, 88), 140, np.uint8)
        self.assertIsNone(frames.read())
        self.assertTrue(frames.publish(image, None, {"seq": 1}))
        self.assertTrue(frames.publish(image, crop, {"seq": 2, "text": "Tiếng Việt"}))
        image.fill(0)
        crop.fill(0)
        frame = frames.read()
        self.assertEqual((frame.width, frame.height), (12, 10))
        self.assertEqual(frame.rgb, bytes([20]) * 360)
        self.assertEqual(frame.crop, bytes([140]) * 7744)
        self.assertEqual(frame.info, {"seq": 2, "text": "Tiếng Việt"})
        self.assertIsNone(frames.read())
        self.assertTrue(frames.publish(image, None, {}))
        self.assertFalse(frames.read().crop)

    def test_bad_preview_and_abandoned_lock(self):
        frames = Latest(CONTEXT)
        rgb = np.zeros((12, 14, 3), np.uint8)
        with frames._lock:
            self.assertFalse(frames.publish(rgb, None, {}))
            self.assertIsNone(frames.read())
        for a in (rgb[:, ::-1], rgb.astype(float), rgb[:0], rgb[:, :, 0]):
            with self.assertRaises(ValueError):
                frames.publish(a, None, {})
        with self.assertRaises(ValueError):
            frames.publish(rgb, np.zeros((10, 10), np.uint8), {})
        with self.assertRaises(ValueError):
            frames.publish(rgb, None, {"big": "x" * 32769})

    def test_mailbox_no_overwrite_abort_releases_writer(self):
        box = Mailbox(CONTEXT, self.ctrl)
        output = Emitter(box)
        for i in range(box.SLOTS):
            output("test", number=i)
        worker = Thread(target=lambda: output("late"), daemon=True)
        worker.start()
        sleep(.03)
        self.assertTrue(worker.is_alive())
        self.ctrl.abort.value = 1
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertEqual([m["number"] for m in box.drain()], list(range(box.SLOTS)))
        self.assertEqual(box.drain(), [])
        with self.assertRaises(ValueError):
            box.send_bytes(b"x" * (box.LIMIT + 1))

    def test_threaded_mailbox_rotation(self):
        box = Mailbox(CONTEXT, self.ctrl)
        send = Emitter(box)

        def produce():
            for i in range(250):
                send("tick", seq=i, text="mốc")

        thread = Thread(target=produce, daemon=True)
        thread.start()
        all_items = []
        deadline = monotonic() + 10
        while thread.is_alive() and monotonic() < deadline:
            all_items.extend(box.drain())
            sleep(.002)
        all_items.extend(box.drain())
        self.ctrl.abort.value = 1
        thread.join(1)
        self.assertEqual([m["seq"] for m in all_items], list(range(250)))
        self.assertTrue(all(m["text"] == "mốc" for m in all_items))

    def test_cancel_before_reader_never_opens_camera(self):
        self.ctrl.finish.value = 1
        reader = Reader(self.req, self.ctrl, lambda *_a, **_k: None)
        with patch("lipvision.engine.Camera") as camera:
            reader.thread.start()
            reader.thread.join(2)
            camera.assert_not_called()
        reader.close()
        self.assertFalse(self.ctrl.camera.value)

    def test_failed_tracker_falls_back_to_preview(self):
        box = Mailbox(CONTEXT, self.ctrl)
        pipeline = Pipeline(self.req, self.ctrl, Latest(CONTEXT), Emitter(box))
        with patch("lipvision.engine.Tracker", side_effect=FileNotFoundError):
            pipeline.initialize()
        pipeline.close()
        events = box.drain()
        self.assertEqual(events[0]["type"], "model_error")
        self.assertFalse(events[-1]["tracking"])
        self.assertFalse(events[-1]["recognition"])

    def test_live_boundaries_reset_motion_without_reloading_tracker(self):
        from lipvision.native import Frame
        from lipvision.tracking import Observation

        pipeline = Pipeline(Request("live", Settings()), self.ctrl, MagicMock(), MagicMock())
        pipeline.reader = MagicMock(fps=25, skipped=0)
        pipeline.reader.queue.stats = (0, 0)
        pipeline.infer = MagicMock(disabled=False)
        pipeline.tracker = MagicMock(edge=640)
        activity = pipeline.tracker.geometry.reset_activity
        pipeline.tracker.process.return_value = Observation(1, "test")
        frame = Frame(np.zeros((8, 8, 3), np.uint8), 0, monotonic())
        pipeline._process(frame)
        activity.assert_not_called()
        self.ctrl.boundary.value += 1
        pipeline._process(replace(frame, media_ms=40))
        activity.assert_called_once()
        self.ctrl.paused.value = 1
        pipeline._process(replace(frame, media_ms=80))
        pipeline._process(replace(frame, media_ms=120))
        activity.assert_called_once()
        self.ctrl.paused.value = 0
        pipeline._process(replace(frame, media_ms=160))
        pipeline._process(replace(frame, media_ms=200))
        self.assertEqual(activity.call_count, 2)
        pipeline.tracker.reset.assert_not_called()
        self.assertFalse(self.ctrl.camera.value)

    def test_invalid_byte_fallback_does_not_break_later_segments(self):
        from lipvision.engine import Inference
        from lipvision.recognition import Decoded
        from lipvision.sequence import Segment

        box = Mailbox(CONTEXT, self.ctrl)
        adapter = MagicMock(backend="cpu", notice="")
        adapter.recognize.side_effect = [Decoded(text, None, 1.0, "cpu") for text in ("x\x00", "y\ufffd", "")]
        with patch("lipvision.engine.Catalogue") as catalogue, patch("lipvision.engine.adapter_for", return_value=adapter):
            catalogue.return_value.require.return_value.name = "test"
            infer = Inference(Request("live", Settings()), self.ctrl, Emitter(box))
            try:
                for i in range(3):
                    self.assertTrue(infer.submit(Segment(i*500, (i+1)*500, np.zeros((8, 88, 88)), monotonic())))
            finally:
                infer.close()
        events = box.drain()
        self.assertFalse(infer.disabled)
        self.assertEqual([e["cue"] for e in events if e["type"] == "result"], [None] * 3)

    def test_loading_before_live_and_never_when_only_previewing(self):
        # This test has no frame producer and cannot open any hardware.
        box = Mailbox(CONTEXT, self.ctrl)
        model = MagicMock()
        model.name = "test"
        adapter = MagicMock(backend="cpu")
        catalogue = MagicMock()
        catalogue.return_value.require.return_value = model
        with patch("lipvision.engine.Catalogue", catalogue), patch("lipvision.engine.Tracker"), \
                patch("lipvision.engine.adapter_for", return_value=adapter), \
                patch("lipvision.engine.Camera", side_effect=AssertionError("Unexpected capture")):
            for req in (Request("preview", Settings(), "clip"), Request("analyze", Settings(), "clip"),
                        Request("live", Settings())):
                pipeline = Pipeline(req, self.ctrl, Latest(CONTEXT), Emitter(box))
                try:
                    pipeline.initialize()
                    if req.kind == "live":
                        adapter.load.assert_called_once()
                        self.assertTrue(pipeline.infer.prepared.is_set())
                    else:
                        adapter.load.assert_not_called()
                finally:
                    pipeline.close()
            events = [x["type"] for x in box.drain()]
            self.assertEqual(events.count("loaded"), 1)
            self.assertNotIn("camera", events)

    def test_unavailable_live_model_does_not_block_capture_preparation(self):
        cfg = Settings(model="unknown")
        req = Request("live", cfg)
        box = Mailbox(CONTEXT, self.ctrl)
        pipeline = Pipeline(req, self.ctrl, Latest(CONTEXT), Emitter(box))
        with patch("lipvision.engine.Tracker"), patch("lipvision.engine.Camera") as camera:
            pipeline.initialize()
            self.assertTrue(pipeline.infer.prepared.is_set())
            self.assertTrue(pipeline.infer.disabled)
            camera.assert_not_called()
            pipeline.close()
        self.assertIn("model_error", [m["type"] for m in box.drain()])


class ProcessTests(LocalTest):
    def worker(self, request):
        self.task = Task(request)
        self.addCleanup(self.task.close)
        self.frames = 0
        self.events = []
        self.image = None
        return self.task

    def wait_until(self, predicate, timeout=65):
        start = monotonic()
        while not predicate():
            self.events.extend(self.task.poll())
            image = self.task.frames.read()
            if image is not None:
                self.image = image
                self.frames += 1
            if self.task.closed and not predicate():
                self.fail(f"Premature end {self.events}")
            if monotonic() - start > timeout:
                self.fail(f"Worker timeout {self.events}")
            sleep(.012)

    def kinds(self, kind):
        return [msg for msg in self.events if msg["type"] == kind]

    def complete(self, timeout=65):
        self.wait_until(lambda: self.task.closed, timeout)
        self.assertFalse(self.kinds("error"), self.kinds("error"))
        self.assertEqual(len(self.kinds("done")), 1)
        self.assertFalse(self.task.failed)
        self.assertEqual(self.task.poll(), [])
        return self.kinds("done")[0]

    def test_paused_preview_seek_resume_eof_restart(self):
        require_models()
        path = str(require_vlr())
        task = self.worker(Request("preview", MOTION, path, paused=True))
        self.wait_until(lambda: self.frames > 0)
        self.assertTrue(task.control.paused.value)
        self.assertEqual(self.image.info["at"], 0)
        self.assertEqual(len(self.image.crop), 88 * 88)
        self.assertFalse(self.kinds("loaded"))
        task.control.seek(4350)
        self.wait_until(lambda: self.image.info["at"] >= 4350)
        self.assertLess(self.image.info["at"], 4400)
        task.control.speed.value = 3.0
        task.control.paused.value = 0
        self.wait_until(lambda: self.kinds("eof"))
        self.assertTrue(task.control.paused.value)
        task.control.seek(0)
        self.wait_until(lambda: self.image.info["at"] < 50)
        task.stop(graceful=True)
        self.assertFalse(self.complete()["cancelled"])

    def test_invalid_file_is_recoverable(self):
        path = self.tmp / "input.mp4"
        path.write_bytes(b"Broken" * 32)
        task = self.worker(Request("analyze", MOTION, str(path)))
        self.wait_until(lambda: task.closed)
        self.assertTrue(task.failed)
        self.assertTrue(self.kinds("error"))
        self.assertFalse(self.kinds("camera"))
        path.unlink()

    def test_cancel_while_analyzing(self):
        task = self.worker(Request("analyze", MOTION, str(require_clip())))
        self.wait_until(lambda: self.frames > 1)
        self.assertFalse(self.kinds("camera"))
        start = monotonic()
        task.stop()
        self.wait_until(lambda: task.closed, 6)
        self.assertLess(monotonic() - start, 6)
        self.assertFalse(task.control.camera.value)
        self.assertFalse(self.kinds("result"))
        self.assertTrue(task.control.abort.value)

    def test_worker_crash_does_not_block_parent_or_next_task(self):
        task = self.worker(Request("preview", MOTION, str(require_vlr()), paused=True))
        self.wait_until(lambda: self.frames > 0)
        task.process.terminate()
        self.wait_until(lambda: task.closed, 10)
        self.assertTrue(task.failed)
        self.assertTrue(self.kinds("error"))
        self.worker(Request("analyze", MOTION, str(require_vlr())))
        summary = self.complete()
        self.assertEqual(summary["processed"], 115)
        self.assertEqual(summary["cues"], 0)
        self.assertFalse(self.kinds("loaded"))

    def test_owner_crash_stops_paused_worker(self):
        path = str(require_vlr())
        report = CONTEXT.RawValue("q", 0)
        owner = CONTEXT.Process(target=_preview_owner, args=(path, report))
        owner.start()
        worker = None
        try:
            deadline = monotonic() + 40
            while not report.value and owner.is_alive() and monotonic() < deadline:
                sleep(.015)
            pid = report.value
            self.assertGreater(pid, 0)
            process = psutil.Process(pid)
            self.assertEqual(process.ppid(), owner.pid)
            worker = process
            owner.terminate()
            owner.join(5)
            self.assertFalse(owner.is_alive())
            worker.wait(timeout=8)
            self.assertFalse(worker.is_running())
        finally:
            report.value = -1
            owner.join(3)
            if owner.is_alive():
                owner.terminate()
                owner.join(3)
            if worker is not None and worker.is_running():
                worker.terminate()
                worker.wait(timeout=5)
            owner.close()

    def test_missing_or_wrong_language_keeps_motion(self):
        require_models()
        cfg = Settings(model=VI_ID, language="en")
        self.worker(Request("analyze", cfg, str(require_vlr())))
        report = self.complete()
        self.assertTrue(self.kinds("model_error"))
        self.assertGreater(report["usable"], 80)
        self.assertEqual(report["cues"], 0)
        self.assertFalse(self.kinds("loading"))

    def test_model_verification_in_worker(self):
        require_models(EN_ID)
        cfg = Settings(model=EN_ID, language="en", backend="cpu")
        self.worker(Request("verify", cfg))
        self.complete()
        self.assertEqual(self.kinds("verified")[0]["backend"], "CPU")
        self.assertEqual(self.frames, 0)

    def test_vietnamese_inference_on_silent_video(self):
        require_models(VI_ID)
        self.worker(Request("analyze", Settings(), str(require_vlr())))
        summary = self.complete(120)
        self.assertEqual(summary["processed"], 115)
        self.assertEqual(summary["dropped"], 0)
        self.assertEqual(summary["segments"], summary["cues"])
        self.assertGreaterEqual(summary["cues"], 1)
        self.assertEqual(self.kinds("loaded")[0]["backend"], "PyTorch CPU")
        self.assertFalse(self.kinds("model_error"))
        result = self.kinds("result")[0]
        cue = Cue(**result["cue"])
        self.assertGreater(len(cue.text.split()), 2)
        self.assertEqual(cue.original, cue.text)
        self.assertEqual(cue.language, "vi")
        self.assertFalse(cue.edited)
        self.assertLessEqual(cue.end_ms, 5000)
        self.assertLessEqual(cue.score, 0)
        self.assertGreater(result["latency_ms"], 0)
        self.assertGreaterEqual(result["end_to_end_ms"], result["latency_ms"])

    def test_no_face_video_does_not_load_vsr(self):
        require_models(VI_ID)
        self.worker(Request("analyze", Settings(), str(require_vlr(3))))
        summary = self.complete()
        self.assertEqual(summary["usable"], 0)
        self.assertEqual(summary["segments"], 0)
        self.assertFalse(self.kinds("loading"))
        self.assertFalse(self.kinds("result"))

    def test_close_before_startup_completes(self):
        task = self.worker(Request("preview", MOTION, str(require_vlr()), paused=True))
        task.close()
        self.assertTrue(task.closed)
        task.close()
        task.stop()
        self.assertFalse(task.control.camera.value)
