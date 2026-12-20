"""Qt instrument and signal tests with the offscreen plugin. No window is shown."""
from dataclasses import asdict, replace
import os
from time import monotonic, sleep
from unittest.mock import MagicMock, patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from lipvision.registry import EN_ID, VI_ID, MOTION_ONLY, Model, ModelError, ROOT
from lipvision.settings import Settings, load
from lipvision.subtitles import Cue, read_snapshot, render, timestamp
from lipvision.ui.editor import CueDialog
from lipvision.ui.theme import configure_fonts, DARK, LIGHT
from lipvision.ui.widgets import choose
from lipvision.ui.window import Window, NAV
from support import LocalTest, require_models, require_vlr, require_clip


def _live_file_worker(request, control, frames, mailbox):
    """Spawn target for the integration test only. Install both guards before entering the engine."""
    import cv2
    from lipvision import engine
    from lipvision.formats import EDGES
    from lipvision.transport import _entry
    from scripts.stream_probe import PacedFile

    class Replay(PacedFile):
        def frames(self):
            yield from super().frames()
            # Keep the source available so the test can pause after the first decoded cue.
            deadline = monotonic() + 30
            while not control.finish.value and not control.abort.value and monotonic() < deadline:
                sleep(.02)

    file = Replay(require_vlr(5), EDGES[request.settings.quality])
    with patch.object(cv2, "VideoCapture", side_effect=AssertionError("Physical devices forbidden")), \
            patch.object(engine, "Camera", return_value=file):
        _entry(request, control, frames, mailbox)


class WidgetTests(LocalTest):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            raise RuntimeError("These tests require offscreen rendering.")
        cls.app = QApplication.instance() or QApplication([])
        if cls.app.platformName() != "offscreen":
            raise RuntimeError("Wrong Qt platform.")
        cls.app.setStyle("Fusion")
        configure_fonts(cls.app)

    def setUp(self):
        super().setUp()
        self.window = Window(Settings(folder=str(self.tmp)))
        self.addCleanup(self.finish)
        self.window.heartbeat.stop()
        self.window.monitor_timer.stop()
        self.window.camera_names = ["Test device"]
        self.window.configure()

    def finish(self):
        self.window.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def snapshot(self, tag):
        for _ in range(3):
            self.app.processEvents()
            shot = self.window.grab()
        self.assertFalse(shot.isNull())
        self.assertFalse(self.window.isVisible())
        if os.environ.get("LIPVISION_TEST_RENDER") == "1":
            self.assertTrue(shot.save(str(ROOT / ".work" / f"ui-{tag}.png")))

    def pump(self, predicate, timeout=60):
        deadline = monotonic() + timeout
        w = self.window
        while not predicate():
            w.tick()
            self.app.processEvents()
            if monotonic() > deadline:
                self.fail(f"UI timeout · {w.running} · {w.message.text()} · {w.video.note.text()}")
            sleep(.012)

    def test_all_pages_offscreen_both_palettes(self):
        w = self.window
        self.assertFalse(w.isVisible())
        self.assertEqual(len(NAV), 10)
        self.assertIsNone(w.task)
        self.assertFalse(w.db.path.exists())
        w.diagnostics.fill([("Python", "Test")])
        with patch("lipvision.ui.playback.Task", side_effect=AssertionError("unexpected worker")):
            for theme, width, height in (("dark", 1290, 800), ("light", 876, 675)):
                w.cfg = replace(w.cfg, theme=theme)
                w.configure()
                w.resize(width, height)
                w._density()
                self.assertEqual(w.colors, DARK if theme == "dark" else LIGHT)
                for key in NAV:
                    w.buttons[key].click()
                    self.assertEqual(w.current, key)
                    self.assertTrue(w.buttons[key].isChecked())
                    self.assertEqual(w.stack.currentWidget(), w.views[key])
                    self.snapshot(f"{theme}-{key}")
                    self.assertLessEqual(w.views[key].horizontalScrollBar().maximum(), 1, key)
        self.assertFalse(w.db.path.exists())
        self.assertTrue(w.live.start.isEnabled())
        self.assertFalse(w.live.stop.isEnabled())
        self.assertFalse(w.video.start.isEnabled())

    def test_language_and_backend_controls(self):
        require_models(VI_ID, EN_ID)
        w, form = self.window, self.window.preferences
        self.assertTrue(choose(form.model, EN_ID))
        self.assertEqual(form.language.currentData(), "en")
        self.assertFalse(form.decoder.isEnabled())
        self.assertTrue(form.backend.isEnabled())
        choose(form.backend, "gpu1")
        self.assertEqual(form.values().backend, "gpu1")
        with patch.object(Model, "check", side_effect=ModelError("missing")):
            choose(form.language, "vi")
            self.assertEqual(form.message.property("role"), "warning")
            with self.assertRaises(ModelError):
                form.values()
            with patch.object(Settings, "save", side_effect=AssertionError("invalid settings")):
                w.save_preferences()
            self.assertEqual(w.message.property("role"), "warning")
        choose(form.language, "en")
        choose(form.language, "vi")
        self.assertEqual(form.model.currentData(), VI_ID)
        self.assertTrue(form.decoder.isEnabled())
        self.assertFalse(form.backend.isEnabled())
        choose(form.decoder, "beam")
        self.assertEqual(form.values().decoder, "beam")
        self.assertEqual(form.values().language, "vi")
        self.assertEqual(form.values().backend, "cpu")
        choose(form.model, MOTION_ONLY)
        self.assertFalse(form.language.isEnabled())
        self.assertEqual(form.values().language, "vi")
        self.assertFalse(form.short_phrases.isEnabled())
        self.assertFalse(form.backend.isEnabled())
        self.assertFalse(form.decoder.isEnabled())

    def test_quick_language_and_short_mode_stay_in_sync(self):
        require_models(VI_ID, EN_ID)
        w = self.window
        w.cfg = replace(w.cfg, model=MOTION_ONLY)
        w.configure()
        self.assertIn("Không tạo chữ", w.live.quick_model.currentText())
        self.assertFalse(w.live.short_phrases.isEnabled())
        self.assertFalse(w.live.finalize.isEnabled())
        choose(w.live.camera, 3)
        target = self.tmp / "quick.json"
        original = Settings.save
        with patch.object(Settings, "save", new=lambda value: original(value, target)):
            choose(w.live.quick_model, EN_ID)
            w.live.quick_model.activated.emit(w.live.quick_model.currentIndex())
            self.assertEqual(w.cfg.language, "en")
            self.assertEqual(w.video.quick_model.currentData(), EN_ID)
            self.assertEqual(w.preferences.model.currentData(), EN_ID)
            w.video.short_phrases.click()
            self.assertFalse(w.live.short_phrases.isChecked())
            self.assertFalse(w.preferences.values().short_phrases)
            with patch.object(Model, "check", side_effect=ModelError("missing")):
                choose(w.video.quick_model, VI_ID)
                w.video.quick_model.activated.emit(w.video.quick_model.currentIndex())
                self.assertEqual(w.video.quick_model.currentData(), EN_ID)
            choose(w.video.quick_model, VI_ID)
            w.video.quick_model.activated.emit(w.video.quick_model.currentIndex())
            self.assertEqual(w.cfg.language, "vi")
            self.assertEqual(w.live.camera.currentData(), 3)
            self.assertEqual(load(target)[0], w.cfg)
        self.assertIsNone(w.task)
        with patch.object(Settings, "save", side_effect=OSError("read only")):
            w.live.short_phrases.click()
            self.assertFalse(w.live.short_phrases.isChecked())

    def test_alternative_is_an_edit_only_when_applied(self):
        w = self.window
        original = Cue.predicted(0, 500, "A", EN_ID, "en", -1.4, "ctc_sequence_logp", ("B", "C"))
        w.editor.fill([original])
        self.assertIn("chuỗi CTC", w.editor.score.text())
        self.assertIn("2 phương án", w.editor.note.text())
        dialog = CueDialog(w, original)
        try:
            dialog.suggestions.activated.emit(2)
            self.assertEqual(dialog.text.toPlainText(), "C")
            self.assertIsNone(dialog.value)
            dialog.commit()
            self.assertTrue(dialog.value.edited)
            self.assertEqual(dialog.value.text, "C")
            self.assertEqual(dialog.value.restore(), original)
        finally:
            dialog.deleteLater()

    def test_change_language_in_preview_does_not_stop_or_seek(self):
        require_models(VI_ID, EN_ID)
        w = self.window
        task = w.task = MagicMock()
        task.request.kind = "preview"
        task.control.paused.value = 1
        w.video_path = "test.mp4"
        w.position = 483
        try:
            w.sync_controls()
            with patch.object(Settings, "save") as save:
                choose(w.video.quick_model, EN_ID)
                w.video.quick_model.activated.emit(w.video.quick_model.currentIndex())
                save.assert_called_once()
            self.assertEqual(w.cfg.language, "en")
            self.assertEqual(w.position, 483)
            self.assertIn("Xem trước", w.video.mode.text())
            self.assertTrue(w.video.start.isEnabled())
            task.stop.assert_not_called()
            task.control.seek.assert_not_called()
        finally:
            w.task = None

    def test_fallback_when_config_has_unavailable_model(self):
        w = self.window
        self.assertEqual(w.valid_settings(Settings(model="missing")).model, MOTION_ONLY)
        self.assertEqual(w.valid_settings(Settings(model=EN_ID, language="vi")).model, MOTION_ONLY)
        choose(w.models.select, MOTION_ONLY)
        self.assertFalse(w.models.download.isEnabled())
        self.assertFalse(w.models.import_file.isEnabled())
        self.assertFalse(w.models.verify.isEnabled())
        choose(w.models.select, VI_ID)
        self.assertIn("SO_seed17.pt", w.models.instructions.text())
        self.assertTrue(w.models.verify.isEnabled())

    def test_save_settings_and_restore_form(self):
        w = self.window
        form = w.preferences
        target = self.tmp / "settings.json"
        original = Settings.save
        choose(form.theme, "light")
        choose(form.camera, 3)
        choose(form.model, MOTION_ONLY)
        form.landmarks.setChecked(False)
        form.chart.setChecked(False)
        with patch.object(Settings, "save", lambda cfg: original(cfg, target)):
            form.save.click()
        self.assertEqual(load(target)[0], w.cfg)
        self.assertFalse(w.live.feed.show_landmarks)
        self.assertTrue(w.video.plot.isHidden())
        self.assertTrue(w.lab.display.isHidden())
        self.assertEqual(w.colors, LIGHT)
        self.assertEqual(w.live.camera.currentData(), 3)
        form.defaults.click()
        self.assertEqual(form.theme.currentData(), "dark")
        self.assertTrue(form.chart.isChecked())
        self.assertEqual(load(target)[0].theme, "light")

    def test_editor_edit_export_import_restore_history(self):
        w = self.window
        w.navigate("editor")
        first = Cue.predicted(0, 1500, "Dòng để thử bộ soạn thảo", "test", "vi", -1.0)
        dialog = CueDialog(w, first)
        dialog.start.setText("00:03")
        dialog.commit()
        self.assertTrue(dialog.warning.text())
        self.assertIsNone(dialog.value)
        dialog.start.setText("00:00.500")
        dialog.text.setPlainText("Nội dung sửa <img src='file:///x'>")
        dialog.commit()
        w.cues = [dialog.value]
        w._edited(dialog.value)
        self.assertTrue(w.dirty)
        self.assertTrue(w.editor.restore.isEnabled())
        self.assertEqual(w.editor.raw.text(), first.original)
        self.assertEqual(w.editor.raw.textFormat(), Qt.TextFormat.PlainText)
        self.assertNotIn("<img", w.editor.grid.item(0, 2).toolTip())
        with patch("lipvision.ui.actions.QApplication") as qt:
            w.editor.copy.click()
            qt.clipboard().setText.assert_called_once_with(dialog.value.text)

        filename = self.tmp / "phiên.json"
        choose(w.editor.format, "json")
        with patch("lipvision.ui.actions.QFileDialog.getSaveFileName", return_value=(str(filename), "")):
            w.editor.export.click()
        self.assertEqual(read_snapshot(filename), w.cues)
        self.assertFalse(w.dirty)
        w.cues = []
        w.update_cues()
        with patch("lipvision.ui.actions.QFileDialog.getOpenFileName", return_value=(str(filename), "")):
            w.editor.import_file.click()
        self.assertEqual(w.cues, [dialog.value])
        w.editor.restore.click()
        self.assertEqual(w.cues, [first])
        self.assertFalse(w.editor.restore.isEnabled())
        with patch("lipvision.ui.actions.QInputDialog.getText", return_value=("Thử lịch sử", True)):
            w.editor.save.click()
        self.assertFalse(w.dirty)
        w.navigate("history")
        self.assertEqual(w.history.grid.rowCount(), 1)
        w.history.open.click()
        self.assertEqual(w.current, "editor")
        self.assertEqual(w.cues, [first])
        self.assertIsNone(w.owner)
        w.navigate("history")
        with patch("lipvision.ui.actions.confirm", return_value=True):
            w.history.clear.click()
        self.assertFalse(w.db.entries())

    def test_large_timeline_appends_and_lookup(self):
        w = self.window
        w.video_path = w.owner = "ui-unit"
        w.update_cues()
        for i in range(500):
            cue = Cue(i * 2000, i * 2000 + 1800, f"Kiểm tra {i}")
            w.cues.append(cue)
            w.update_cues(append=True)
        self.assertEqual(w.editor.grid.rowCount(), 500)
        self.assertEqual(w.video.timeline.count(), 500)
        self.assertEqual(w.live.timeline.count(), 0)
        w.display_caption(640500)
        self.assertEqual(w.video.feed.caption, w.cues[320].text)
        self.assertEqual(w.video.timeline.currentRow(), 320)
        w.display_caption(641900)
        self.assertFalse(w.video.feed.caption)
        w.display_caption(0)
        self.assertEqual(w.video.timeline.currentRow(), 0)

    def test_live_controls_without_opening_any_device(self):
        require_models(VI_ID)
        w = self.window
        w.home.live.click()
        self.assertEqual(w.current, "live")
        choose(w.live.camera, 2)
        worker = MagicMock()
        worker.control.paused.value = 0
        worker.control.camera.value = 0
        worker.control.boundary.value = 0

        def pretend(request):
            worker.request = request
            return worker

        with patch("lipvision.ui.playback.Task", side_effect=pretend) as launch:
            launch.assert_not_called()
            w.live.start.click()
            launch.assert_called_once()
            self.assertEqual(worker.request.settings.camera, 2)
            self.assertEqual(w.running, "live")
            self.assertFalse(w.live.quick_model.isEnabled())
            self.assertFalse(w.live.finalize.isEnabled())
            worker.control.camera.value = 1
            w.on_worker({"type": "camera", "active": True})
            self.assertIn("Camera đang bật", w.status.text())
            self.assertTrue(w.live.finalize.isEnabled())
            w.live.finalize.click()
            self.assertEqual(worker.control.boundary.value, 1)
            w.on_worker({"type": "boundary", "submitted": False, "valid": False})
            self.assertIn("Chưa có đoạn", w.live.note.text())
            w.on_worker({"type": "boundary", "submitted": False, "valid": False, "processing": True})
            self.assertIn("đã được chốt", w.live.note.text())
            w.live.pause.click()
            self.assertTrue(worker.control.paused.value)
            self.assertFalse(w.live.finalize.isEnabled())
            w.live.pause.click()
            self.assertFalse(worker.control.paused.value)
            w.navigate("lab")
            self.assertFalse(w.emergency.isHidden())
            self.assertIn("Camera đang bật", w.status.text())
            w.emergency.click()
            worker.stop.assert_called_once_with(True)
            w.emergency.click()
            worker.stop.assert_called_with(False)
            worker.control.camera.value = 0
            w.on_worker({"type": "camera", "active": False})
            self.assertNotIn("đang bật", w.status.text())
        w.task = None

    def test_progress_distinguishes_waiting_from_inference(self):
        live = self.window.live
        status = {"tracking": {"moving": True, "usable": True}, "phrase_ms": 820}
        live.reading_status(status)
        self.assertIn("0.8 s", live.movement.text())
        live.reading_status(dict(status, quiet_ms=250))
        self.assertIn("ngắt câu", live.movement.text())
        live.reading_status(dict(status, decoding=True))
        self.assertIn("Đang đọc", live.movement.text())
        live.reset()
        self.assertNotIn("Đang đọc", live.movement.text())

    def test_choose_alternative_during_live_capture_preserves_original(self):
        w = self.window
        worker = w.task = MagicMock()
        worker.request.kind = "live"
        worker.control.camera.value = 1
        worker.control.paused.value = worker.control.abort.value = 0
        original = Cue.predicted(0, 730, "A", VI_ID, "vi", -1.2, "ctc_context_score", ("B", "C"))
        event = {"type": "result", "backend": "CPU", "latency_ms": 12, "cue": None}
        try:
            w.navigate("live")
            w.resize(876, 675)
            w._density()
            w.awaiting_cues = True
            w.sync_controls()
            w.on_worker(dict(event, cue=asdict(original)))
            self.snapshot("live-alternatives")
            self.assertLessEqual(w.views["live"].horizontalScrollBar().maximum(), 1)
            self.assertLess(w.live.quick_fix.geometry().bottom(), w.views["live"].viewport().height())
            self.assertFalse(w.live.quick_fix.isHidden())
            self.assertTrue(w.editor.locked)
            self.assertIn("Cần xem lại", w.live.timeline.item(0).text())
            self.assertIn("C", w.live.note.text())
            w.live.quick_fix.activated.emit(2)
            self.assertEqual(w.live.feed.caption, "C")
            self.assertEqual(w.cues[0].source, "Đã sửa")
            self.assertEqual(w.cues[0].restore(), original)
            self.assertIn("Đã sửa", w.live.timeline.item(0).text())
            self.assertIn("C", w.live.timeline.item(0).text())
            self.assertEqual(render(w.cues, "txt").strip(), "C")
            filename = self.tmp / "edited.json"
            choose(w.editor.format, "json")
            with patch("lipvision.ui.actions.QFileDialog.getSaveFileName", return_value=(str(filename), "")):
                w.editor.export.click()
            self.assertEqual(read_snapshot(filename), w.cues)
            self.assertFalse(w.dirty)
            w.live.quick_fix.activated.emit(1)
            self.assertTrue(w.dirty)
            self.assertEqual(w.cues[0], original)
            next_item = Cue.predicted(900, 1680, "D", VI_ID, "vi", -2.0)
            w.on_worker(dict(event, cue=asdict(next_item)))
            self.assertTrue(w.live.quick_fix.isHidden())
            w.live.quick_fix.activated.emit(2)
            self.assertEqual(w.cues, [original, next_item])
            self.assertEqual(w.live.feed.caption, "D")
            weak = Cue.predicted(1700, 2490, "E", VI_ID, "vi", -2.0, "ctc_context_score")
            w.on_worker(dict(event, cue=asdict(weak)))
            self.assertIn("Cần xem lại", w.live.note.text())
            self.assertIn("Cần xem lại", w.live.timeline.item(2).text())
            self.assertTrue(w.live.quick_fix.isHidden())
            self.assertEqual(w.live.feed.caption, "E")
            self.assertFalse(weak.edit(1700, 2490, "corrected").needs_review)
            worker.stop.assert_not_called()
        finally:
            w.task = None
            w.clear_live_caption()

    def test_blank_and_error_remove_live_choices_without_editing_earlier_text(self):
        w = self.window
        worker = w.task = MagicMock()
        worker.request.kind = "live"
        worker.control.camera.value = 1
        worker.control.paused.value = worker.control.abort.value = 0
        event = {"type": "result", "backend": "CPU", "latency_ms": 12, "cue": None}
        try:
            w.awaiting_cues = True
            w.sync_controls()
            expected = []
            for i, msg in enumerate((event, event, {"type": "model_error", "message": "Lỗi bộ giải mã"})):
                item = Cue.predicted(i * 800, i * 800 + 750, "A", VI_ID, "vi", -1.2, "ctc_context_score", ("B",))
                expected.append(item)
                w.on_worker(dict(event, cue=asdict(item)))
                self.assertFalse(w.live.quick_fix.isHidden())
                if i == 1:
                    w.live.pause.click()
                w.on_worker(msg)
                self.assertFalse(w.live.feed.caption)
                self.assertFalse(w.live_caption_timer.isActive())
                self.assertTrue(w.live.quick_fix.isHidden())
                self.assertIsNone(w.live.choice_for)
                self.assertNotIn("Có thể là", w.live.note.text())
                w.live.quick_fix.activated.emit(1)
                self.assertEqual(w.cues, expected)
                if i == 1:
                    w.live.pause.click()
            late = Cue.predicted(2800, 3200, "C", VI_ID, "vi", -1.5, "ctc_context_score", ("D",))
            w.on_worker(dict(event, cue=asdict(late)))
            self.assertEqual(w.cues, [*expected, late])
            self.assertTrue(w.live.quick_fix.isHidden())
            self.assertIn("Lỗi mô hình", w.live.mode.text())
            self.assertIn("ngừng tạo chữ", w.live.note.text())
            worker.stop.assert_not_called()
        finally:
            w.task = None
            w.clear_live_caption()

    def test_paced_file_in_live_ui_caption_pause_and_release(self):
        require_models(VI_ID)
        require_vlr(5)
        w = self.window
        w.navigate("live")
        with patch("lipvision.transport._entry", _live_file_worker):
            w.live.start.click()
        task = w.task
        self.assertEqual(w.running, "live")
        self.pump(lambda: bool(w.live.feed.caption) or not w.running, 100)
        self.assertEqual(w.owner, "live")
        self.assertTrue(task.control.camera.value)
        self.assertEqual(w.live.feed.caption, w.cues[-1].text)
        self.assertTrue(w.live_caption_timer.isActive())
        self.assertEqual(w.live.timeline.count(), len(w.cues))
        self.assertFalse(w.live.mouth.frame.isNull())
        w.live.pause.click()
        self.assertFalse(w.live.feed.caption)
        self.assertTrue(task.control.paused.value)
        w.live.pause.click()
        self.assertFalse(task.control.paused.value)
        w.live.stop.click()
        self.pump(lambda: not w.running, 25)
        self.assertTrue(task.closed)
        self.assertFalse(task.control.camera.value)
        self.assertTrue(w.live.feed.frame.isNull())
        self.assertTrue(w.lab.mouth.frame.isNull())
        self.assertTrue(w.cues)
        self.assertTrue(w.dirty)
        self.assertFalse(w.db.path.exists())

    def test_gpu_measurement_only_on_performance_page(self):
        w = self.window
        self.assertIsNone(w.monitor.card)
        with patch("lipvision.diagnostics.Nvidia") as nvml:
            nvml.return_value.sample.return_value = {}
            nvml.return_value.name = ""
            w.resources()
            nvml.assert_not_called()
            w.navigate("perf")
            nvml.assert_called_once()
            self.assertIn("Không có NVML", w.perf.card.text())
            w.perf.display_values({"gpu_name": "Test", "gpu": 17, "vram_used": 200})
            self.assertNotEqual(w.perf.metrics["gpu"].value.text(), "—")
            w.resources()
            self.assertEqual(w.perf.metrics["gpu"].value.text(), "—")
            self.assertEqual(w.perf.metrics["vram_used"].value.text(), "—")
            w.navigate("home")
            nvml.return_value.close.assert_called_once()
            self.assertIsNone(w.monitor.card)

    def test_background_diagnostics_and_transfer_cancel(self):
        w = self.window
        w.navigate("diagnostics")
        self.pump(lambda: not w.busy)
        self.assertGreater(w.diagnostics.grid.rowCount(), 10)
        self.assertIsNone(w.task)
        w.resources()
        self.assertNotEqual(w.perf.metrics["rss"].value.text(), "—")
        self.assertNotEqual(w.perf.metrics["cpu"].value.text(), "—")
        w.navigate("models")

        def controlled(progress):
            progress(1, 4)
            if not w.job_cancel.wait(5):
                raise TimeoutError
            progress(2, 4)

        w.background("files", controlled)
        self.pump(lambda: w.models.progress.value() == 25)
        self.assertFalse(w.models.select.isEnabled())
        w.models.stop_transfer.click()
        self.pump(lambda: not w.busy)
        self.assertTrue(w.models.select.isEnabled())
        self.assertTrue(w.models.transfer.isHidden())
        self.assertIn("hủy", w.message.text())

    def test_video_preview_analysis_timeline_and_overlay(self):
        require_models(VI_ID)
        w = self.window
        path = require_vlr()
        w.resize(1250, 810)
        w._density()
        w.select_video(path)
        self.assertEqual(w.running, "preview")
        self.pump(lambda: not w.video.feed.frame.isNull())
        self.assertEqual(w.duration, 5000)
        self.assertTrue(w.video.slider.isEnabled())
        self.assertTrue(w.task.control.paused.value)
        self.assertFalse(w.lab.mouth.frame.isNull())
        self.assertNotEqual(w.lab.metrics["ratio"].value.text(), "—")
        choose(w.video.speed, 1.5)
        self.assertEqual(w.task.control.speed.value, 1.5)
        w.video.slider.setValue(950)
        self.pump(lambda: w.video.clock.text() >= timestamp(950))
        w.video.play.click()
        self.assertFalse(w.task.control.paused.value)
        self.pump(lambda: w.position > 1350)
        w.video.play.click()
        self.assertTrue(w.task.control.paused.value)
        self.snapshot("real-preview")
        old = Cue(0, 1, "Bản nháp để thử thay thế")
        w.cues, w.owner, w.dirty = [old], None, True
        w.update_cues()
        with patch("lipvision.ui.actions.confirm", return_value=True):
            w.video.start.click()
        self.assertIsNotNone(w.deferred)
        self.assertTrue(w.editor.locked)
        self.pump(lambda: w.running == "analyze")
        self.assertEqual(w.cues, [old])
        self.assertTrue(w.awaiting_cues)
        self.assertTrue(w.video.cancel.isEnabled())
        self.assertFalse(w.editor.add.isEnabled())
        self.assertFalse(w.live.start.isEnabled())
        w.navigate("lab")
        self.pump(lambda: len(w.lab.chart.values) > 4)
        self.snapshot("real-lab")
        self.pump(lambda: not w.running, timeout=120)
        self.assertEqual(w.video.progress.value(), 1000)
        self.assertTrue(w.dirty)
        self.assertGreaterEqual(len(w.cues), 1)
        self.assertNotIn(old, w.cues)
        self.assertFalse(w.awaiting_cues)
        self.assertEqual(w.owner, w.video_path)
        self.assertEqual(w.editor.grid.rowCount(), len(w.cues))
        self.assertEqual(w.video.timeline.count(), len(w.cues))
        self.assertFalse(w.db.path.exists())
        self.assertTrue(w.editor.jump.isEnabled())
        w.navigate("editor")
        self.snapshot("real-cues")
        w.editor.jump.click()
        self.assertEqual(w.current, "video")
        self.pump(lambda: bool(w.video.feed.caption))
        self.assertEqual(w.video.feed.caption, w.cues[0].text)
        self.assertTrue(w.task.control.paused.value)
        self.snapshot("real-caption")
        w.video.stop.click()
        self.pump(lambda: not w.running)
        self.assertEqual(w.position, 0)
        self.assertTrue(w.video.feed.frame.isNull())
        self.assertFalse(w.cues[0].edited)
        self.assertFalse(w.live.start.isHidden())

    def test_unsaved_draft_survives_empty_analysis_and_decoder_error(self):
        require_models(VI_ID)
        w = self.window
        old = Cue(0, 500, "Bản nháp")
        w.cues, w.owner, w.dirty = [old], None, True
        w.update_cues()
        bad = self.tmp / "bad.mp4"
        bad.write_bytes(b"invalid" * 30)
        for path in (require_vlr(3), bad):
            w.video_path = str(path)
            with patch("lipvision.ui.actions.confirm", return_value=False):
                w.analyze()
            self.assertIsNone(w.task)
            with patch("lipvision.ui.actions.confirm", return_value=True):
                w.analyze()
            self.assertTrue(w.awaiting_cues)
            self.pump(lambda: not w.running)
            self.assertFalse(w.awaiting_cues)
            self.assertTrue(w.dirty)
            self.assertIsNone(w.owner)
            self.assertEqual(w.cues, [old])
            self.assertEqual(w.editor.grid.rowCount(), 1)
            self.assertEqual(w.video.timeline.count(), 0)
            self.assertIn("giữ lại", w.video.note.text())

    def test_emergency_prevents_deferred_work(self):
        w = self.window
        w.select_video(require_vlr())
        w.video.start.click()
        self.assertEqual(w.deferred.kind, "analyze")
        w.emergency.click()
        self.assertIsNone(w.deferred)
        self.pump(lambda: not w.running)
        self.assertFalse(w.busy)
        self.assertFalse(w.stopping)
        self.assertFalse(w.cues)

    def test_cancel_and_close_during_processing(self):
        w = self.window
        w.cfg = replace(w.cfg, model=MOTION_ONLY)
        w.configure()
        w.select_video(require_clip())
        w.video.start.click()
        self.pump(lambda: w.running == "analyze" and not w.video.feed.frame.isNull())
        active = w.task
        w.video.cancel.click()
        self.pump(lambda: not w.running, 10)
        self.assertTrue(active.closed)
        self.assertTrue(w.video.start.isEnabled())
        w.video.start.click()
        self.pump(lambda: w.running == "analyze" and not w.video.feed.frame.isNull())
        active = w.task
        self.assertFalse(w.dirty)
        self.assertTrue(w.close())
        self.assertTrue(active.closed)
        self.assertIsNone(w.task)

    def test_close_unsaved_requires_explicit_choice(self):
        w = self.window
        w.cues = [Cue(0, 1000, "Thử lưu")]
        w.dirty = True
        with patch("lipvision.ui.window.confirm", return_value=False) as confirm:
            self.assertFalse(w.close())
            confirm.assert_called_once()
        self.assertTrue(w.dirty)
        self.assertEqual(len(w.cues), 1)

    def test_invalid_input_and_malformed_worker_leave_controls_usable(self):
        w = self.window
        w.select_video("https://example.invalid/clip.mp4")
        self.assertIsNone(w.task)
        self.assertEqual(w.message.property("role"), "error")
        worker = MagicMock()
        worker.request.kind = "preview"
        worker.poll.return_value = [{"corrupt": True}]
        w.task = worker
        w.tick()
        self.assertIsNone(w.task)
        worker.close.assert_called_once()
        self.assertTrue(w.live.start.isEnabled())
        self.assertTrue(w.video.open.isEnabled())
        self.assertEqual(w.message.property("role"), "error")
