"""Library operations. Only user actions write settings, captions or history."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from pathlib import Path
from queue import Queue, Empty
import sqlite3
from threading import Event, Thread

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

from ..diagnostics import inspect_system
from ..history import History
from ..registry import MODELS, MOTION_ONLY, ModelError, VI_ID
from ..settings import Settings
from ..subtitles import export, ordered, read_snapshot, render
from ..transport import Request
from .editor import CueDialog
from .management import set_cameras
from .theme import update_icons
from .widgets import choose


def confirm(parent, title, text):
    box = QMessageBox(parent)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Icon.Question)
    ok = box.addButton("Tiếp tục", QMessageBox.ButtonRole.AcceptRole)
    cancel = box.addButton("Hủy", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(cancel)
    try:
        box.exec()
        return box.clickedButton() is ok
    finally:
        box.deleteLater()


class LibraryActions:
    def connect_library(self):
        self.editor.add.clicked.connect(lambda: self.edit_cue(new=True))
        self.editor.edit.clicked.connect(lambda: self.edit_cue())
        self.editor.grid.cellDoubleClicked.connect(lambda *_: self.edit_cue())
        self.editor.delete.clicked.connect(self.delete_cue)
        self.editor.restore.clicked.connect(self.restore_cue)
        self.editor.copy.clicked.connect(self.copy_cues)
        self.editor.save.clicked.connect(self.save_session)
        self.editor.export.clicked.connect(self.export_cues)
        self.editor.import_file.clicked.connect(self.import_cues)
        self.editor.jump.clicked.connect(self.jump_from_editor)
        self.history.open.clicked.connect(self.open_session)
        self.history.grid.cellDoubleClicked.connect(lambda *_: self.open_session())
        self.history.delete.clicked.connect(lambda: self.remove_history(False))
        self.history.clear.clicked.connect(lambda: self.remove_history(True))
        self.history.refresh.clicked.connect(self.refresh_history)
        self.preferences.save.clicked.connect(self.save_preferences)
        self.preferences.defaults.clicked.connect(self.default_preferences)
        for view in (self.live, self.video):
            view.quick_model.activated.connect(lambda _, source=view: self.quick_recognition(source))
            view.short_phrases.clicked.connect(lambda _, source=view: self.quick_recognition(source))
        self.models.apply.clicked.connect(self.select_model)
        self.models.verify.clicked.connect(self.verify_model)
        self.models.download.clicked.connect(lambda: self.download(self.models.select.currentData()))
        self.models.face_download.clicked.connect(lambda: self.download("face"))
        self.models.import_file.clicked.connect(lambda: self.import_model(self.models.select.currentData()))
        self.models.face_import.clicked.connect(lambda: self.import_model("face"))
        self.models.stop_transfer.clicked.connect(self.cancel_transfer)
        self.diagnostics.scan.clicked.connect(self.scan)
        self.jobs = Queue()
        self.job_cancel = Event()
        self.busy = ""

    def can_replace(self):
        return not self.dirty or confirm(
            self, "Phụ đề chưa lưu", "Thao tác này thay nội dung đang sửa. Tiếp tục và bỏ bản chưa lưu?")

    def update_cues(self, select=None, *, append=False):
        self.editor.linked = bool(self.video_path and self.owner == self.video_path)
        self.editor.linkable = bool(self.cues and self.video_path and self.owner is None)
        self.editor.fill(self.cues, select, append)
        self.home.total.setText(f"{len(self.cues)} đoạn" if self.cues else "Chưa có đoạn")
        self.home.recent.setText(self.cues[-1].text[:132] if self.cues else
                                 "Kết quả sẽ xuất hiện sau khi phân tích.")
        mode = self.cfg.model == MOTION_ONLY
        self.live.set_cues(self.cues if self.owner == "live" else [],
                           "Chế độ đo chuyển động không tạo lời." if mode else
                           "Các đoạn nhận diện sẽ xuất hiện khi có chuyển động môi rõ.", append)
        self.video.set_cues(self.cues if self.video_path and self.owner == self.video_path else [],
                            "Chế độ đo chuyển động không tạo lời." if mode else
                            "Bấm Phân tích từ đầu để tạo phụ đề cho toàn bộ video.", append)
        if self.running == "preview":
            self.display_caption(self.position)

    def _edited(self, item):
        self.cues = ordered(self.cues)
        self.dirty = bool(self.cues)
        self.update_cues(next((i for i, cue in enumerate(self.cues) if cue is item), 0))

    def edit_cue(self, new=False):
        idx = self.editor.grid.currentRow()
        if self.editor.locked or (not new and not 0 <= idx < len(self.cues)):
            return
        at = self.cues[-1].end_ms if self.cues else self.position
        dialog = CueDialog(self, None if new else self.cues[idx], at)
        update_icons(dialog, self.colors)
        try:
            if not dialog.exec():
                return
            value = dialog.value
        finally:
            dialog.deleteLater()
        if new:
            if not self.cues:
                self.owner = self.video_path or None
            self.cues.append(value)
        else:
            self.cues[idx] = value
        self._edited(value)
        if any(a.end_ms > b.start_ms for a, b in zip(self.cues, self.cues[1:])):
            self.tell("Có đoạn chồng lấn thời gian. Kiểm tra lại trước khi xuất.", "warning")

    def restore_cue(self):
        i = self.editor.grid.currentRow()
        if not self.editor.locked and 0 <= i < len(self.cues):
            self.cues[i] = self.cues[i].restore()
            self._edited(self.cues[i])

    def delete_cue(self):
        i = self.editor.grid.currentRow()
        if not self.editor.locked and 0 <= i < len(self.cues) and confirm(
                self, "Xóa phụ đề", "Xóa dòng đang chọn và bản gốc của dòng này khỏi phiên?"):
            self.cues.pop(i)
            self.dirty = bool(self.cues)
            self.update_cues(i)

    def copy_cues(self):
        QApplication.clipboard().setText(render(self.cues, "txt").strip())
        self.tell("Đã sao chép nội dung phụ đề vào bộ nhớ tạm.")

    def import_cues(self):
        if self.editor.locked:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Mở phụ đề LIPVISION", str(self.cfg.data_path),
                                              "Phụ đề LIPVISION (*.json)")
        if not path:
            return
        try:
            items = read_snapshot(Path(path))
        except (OSError, ValueError) as exc:
            self.tell(str(exc), "error")
            return
        if not self.can_replace():
            return
        self.cues, self.owner, self.dirty = items, None, False
        self.update_cues(0)
        self.tell("Đã mở bản JSON. Thông tin gốc do tệp cung cấp. Có thể gắn lại video đang chọn.")

    def jump_from_editor(self):
        if self.editor.locked or self.stopping:
            return
        row = self.editor.grid.currentRow()
        if self.editor.linkable:
            if not confirm(self, "Gắn video", f"Dùng các mốc này cho {Path(self.video_path).name} "
                           "trong phiên hiện tại?"):
                return
            self.owner = self.video_path
            self.update_cues(row)
        self.jump(row)

    def export_cues(self):
        fmt = self.editor.format.currentData()
        destination = self.cfg.data_path
        try:
            destination.mkdir(exist_ok=True, parents=True)
            name = "lipvision-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "." + fmt
            path, _ = QFileDialog.getSaveFileName(self, "Xuất phụ đề", str(destination / name),
                                                   f"{fmt.upper()} (*.{fmt})")
            if not path:
                return
            target = Path(path)
            if not target.suffix:
                target = target.with_suffix("." + fmt)
                if target.exists() and not confirm(self, "Tệp đã tồn tại", "Ghi đè tệp đã có?"):
                    return
            if target.suffix.lower() != "." + fmt:
                raise ValueError(f"Chọn tên tệp có phần mở rộng .{fmt}.")
            if target.resolve().is_relative_to(MODELS.resolve()):
                raise ValueError("Hãy lưu phụ đề ngoài kho mô hình.")
            export(target, self.cues)
            if fmt == "json":
                self.dirty = False
            self.tell(f"Đã xuất {len(self.cues)} đoạn vào {target.name}.")
        except (OSError, ValueError) as exc:
            self.tell(str(exc), "error")

    @property
    def db(self) -> History:
        return History(self.cfg.data_path)

    def save_session(self):
        name, accepted = QInputDialog.getText(self, "Lưu lịch sử", "Tên phiên chỉ lưu trên máy",
                                              text=datetime.now().strftime("Phiên %d/%m/%Y %H.%M"))
        if accepted:
            try:
                self.db.save(name, self.cues)
                self.dirty = False
                self.tell("Đã lưu bản chụp phụ đề, không lưu hình ảnh.")
                self.refresh_history()
            except (OSError, ValueError, sqlite3.Error) as exc:
                self.tell(str(exc), "error")

    def refresh_history(self):
        try:
            self.history.fill(self.db.entries())
        except (OSError, ValueError, sqlite3.Error) as exc:
            self.history.fill([])
            self.tell(f"Không đọc được lịch sử. {exc}", "error")

    def open_session(self):
        i = self.history.grid.currentRow()
        if self.history.locked or not 0 <= i < len(self.history.entries) or not self.can_replace():
            return
        try:
            self.cues = self.db.load(self.history.entries[i].id)
            self.owner, self.dirty = None, False
            self.update_cues(0)
            self.navigate("editor")
        except (OSError, ValueError, sqlite3.Error) as exc:
            self.tell(str(exc), "error")

    def remove_history(self, all_rows=False):
        index = self.history.grid.currentRow()
        if not all_rows and not 0 <= index < len(self.history.entries):
            return
        what = "tất cả các phiên" if all_rows else "phiên đã chọn"
        if not confirm(self, "Xóa lịch sử", f"Xóa vĩnh viễn {what} trong thư mục hiện tại?"):
            return
        try:
            if all_rows:
                self.db.clear()
            else:
                self.db.delete(self.history.entries[index].id)
            self.refresh_history()
            self.tell("Đã xóa lịch sử đã chọn.")
        except (OSError, ValueError, sqlite3.Error) as exc:
            self.tell(str(exc), "error")

    def commit_preferences(self, value: Settings, *, quick=False):
        if self.running in {"live", "analyze", "verify"} or self.busy or self.stopping:
            self.tell("Kết thúc tác vụ hiện tại trước khi thay đổi cấu hình.", "warning")
            return False
        try:
            value.data_path.mkdir(parents=True, exist_ok=True)
            value.save()
        except (OSError, ValueError) as exc:
            self.tell(f"Không lưu được thiết lập. {exc}", "error")
            return False
        if self.running == "preview" and not quick:
            self.stop_task()
        camera = self.live.camera.currentData()
        self.cfg = value
        self.configure()
        if quick:
            choose(self.live.camera, camera)
            self.notice.hide()
            if value.model == MOTION_ONLY:
                self.tell("Chỉ đo chuyển động môi. Chọn tiếng Việt hoặc tiếng Anh để tạo phụ đề.", "warning")
        else:
            self.tell("Đã lưu cài đặt. Các phiên tiếp theo dùng cấu hình mới.")
        return True

    def quick_recognition(self, view):
        key = view.quick_model.currentData()
        try:
            language = self.cfg.language
            if key != MOTION_ONLY:
                model = self.catalogue.require(key)
                model.check(self.catalogue.root, full=False)
                language = model.language
            value = replace(self.cfg, model=key, language=language, short_phrases=view.short_phrases.isChecked())
            if value == self.cfg or self.commit_preferences(value, quick=True):
                return
        except (ModelError, OSError, ValueError) as exc:
            self.tell(str(exc), "warning")
        self.configure_recognition()

    def save_preferences(self):
        try:
            chosen = self.preferences.values()
            if chosen.model != MOTION_ONLY:
                self.catalogue.require(chosen.model, chosen.language).check(full=False)
            self.commit_preferences(chosen)
        except (OSError, ValueError, ModelError) as exc:
            self.tell(str(exc), "warning")

    def default_preferences(self):
        self.preferences.populate(self.valid_settings(Settings()), self.camera_names)
        self.tell("Đã điền mặc định. Bấm Lưu cài đặt để áp dụng.")

    def select_model(self):
        key = self.models.select.currentData()
        try:
            language = self.cfg.language
            if key != MOTION_ONLY:
                model = self.catalogue.require(key)
                model.check(full=False)
                language = model.language
            self.commit_preferences(replace(self.cfg, model=key, language=language,
                                            backend="cpu" if key == VI_ID else self.cfg.backend))
        except (ModelError, OSError) as exc:
            self.tell(str(exc), "error")

    def verify_model(self):
        if self.running or self.busy:
            return
        key = self.models.select.currentData()
        try:
            model = self.catalogue.require(key)
            model.check(full=False)
            cfg = replace(self.cfg, model=key, language=model.language)
            self.launch(Request("verify", cfg))
        except (ModelError, OSError, ValueError) as exc:
            self.tell(str(exc), "error")

    def download(self, key):
        if self.busy or self.running:
            return
        if key == "face":
            info = "Tải Face Landmarker từ Google (~3,8 MB)?"
        elif key == VI_ID:
            info = ("Tải VietLip SO17 tiếng Việt từ GitHub (~974 MB) để thử nghiệm cục bộ? "
                    "Tác giả chưa nêu giấy phép phân phối lại cho trọng số. Không gửi hình ảnh.")
        else:
            info = ("Tải Auto-AVSR tiếng Anh từ Hugging Face (~203 MB)? Trọng số này chỉ dành cho "
                    "nghiên cứu phi thương mại. Không gửi hình ảnh.")
        if confirm(self, "Tải tài nguyên", info):
            self.background("files", lambda progress: self.catalogue.download(key, progress))

    def import_model(self, key):
        if self.busy or self.running:
            return
        title, pattern = {
            "face": ("Chọn face_landmarker.task", "MediaPipe (*.task)"),
            VI_ID: ("Chọn SO_seed17.pt có vi.model và vi_units.txt bên cạnh", "SO17 (*.pt)")
        }.get(key, ("Chọn ONNX có tokens.json bên cạnh", "ONNX (*.onnx)"))
        path, _ = QFileDialog.getOpenFileName(self, title, "", pattern)
        if path:
            self.background("files", lambda progress: self.catalogue.import_weights(key, Path(path), progress))

    def scan(self):
        if not self.busy:
            self.background("scan", lambda _: inspect_system(self.catalogue))

    def cancel_transfer(self):
        if self.busy == "files":
            self.job_cancel.set()
            self.models.stop_transfer.setEnabled(False)
            self.models.progress_text.setText("Đang hủy…")

    def background(self, kind, fn):
        if self.busy:
            return
        self.busy = kind
        self.job_cancel.clear()
        if kind == "files":
            self.models.transfer.show()
            self.models.stop_transfer.setEnabled(True)
            self.models.progress_text.setText("Đang mở nguồn…")
            self.models.progress.setRange(0, 100)
            self.models.progress.setValue(0)
        self.sync_controls()

        def work():
            last = -1

            def progress(current, total):
                nonlocal last
                if self.job_cancel.is_set():
                    raise InterruptedError("Đã hủy tác vụ.")
                value = current * 100 // total
                if value != last:
                    last = value
                    self.jobs.put(("progress", (last, current, total)))

            try:
                self.jobs.put((kind, fn(progress)))
            except InterruptedError as exc:
                self.jobs.put(("cancelled", str(exc)))
            except Exception as exc:
                self.jobs.put(("error", f"{type(exc).__name__} · {str(exc)[:420]}"))

        Thread(target=work, daemon=True, name="LipvisionMaintenance").start()

    def pump_jobs(self):
        while True:
            try:
                kind, value = self.jobs.get_nowait()
            except Empty:
                return
            if kind == "progress":
                pct, received, total = value
                self.models.progress.setValue(pct)
                if not self.job_cancel.is_set():
                    self.models.progress_text.setText(f"{pct}%  ·  {received/1e6:.1f} / {total/1e6:.1f} MB")
                continue
            self.busy = ""
            self.models.transfer.hide()
            self.sync_controls()
            if kind == "scan":
                self.diagnostics.fill(value)
            elif kind == "cameras":
                self.camera_names = value
                for combo in (self.live.camera, self.preferences.camera):
                    current = combo.currentData()
                    set_cameras(combo, value, current if current is not None else self.cfg.camera)
                if not value:
                    self.tell("Không tìm được tên camera. Có thể chọn chỉ số thiết bị thủ công.", "warning")
            elif kind == "files":
                self.models.refresh()
                self.tell("Đã cập nhật tệp và kiểm tra SHA-256.")
            elif kind == "cancelled":
                self.tell("Đã hủy thao tác với tệp mô hình.", "warning")
            else:
                self.tell(str(value), "error")
