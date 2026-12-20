"""Event-loop side of the capture state machine. Qt never calls a decoder directly."""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, QTimer
from PySide6.QtWidgets import QFileDialog

from ..formats import DEMUXERS
from ..registry import MOTION_ONLY, local_file
from ..subtitles import Cue, timestamp
from ..transport import Request, Task
from .theme import icon
from .widgets import number, safe_tip, set_role


class Playback:
    def connect_media(self):
        self.task = None
        self.deferred = None
        self.stopping = self.at_end = self.draining = self.motion_fallback = False
        self.awaiting_cues = False
        self.video_path = ""
        self.position = self.duration = 0
        self.backend = self.loaded_name = ""
        self.live_caption_timer = QTimer(self)
        self.live_caption_timer.setSingleShot(True)
        self.live_caption_timer.timeout.connect(self.clear_live_caption)
        self.live.refresh.clicked.connect(self.find_cameras)
        self.live.start.clicked.connect(self.live_start)
        self.live.stop.clicked.connect(lambda: self.stop_task(True))
        self.live.pause.clicked.connect(self.pause_live)
        self.live.finalize.clicked.connect(self.finalize_live)
        self.live.quick_fix.activated.connect(self.choose_live_alternative)
        self.video.open.clicked.connect(self.open_video)
        self.video.start.clicked.connect(self.analyze)
        self.video.play.clicked.connect(self.play)
        self.video.stop.clicked.connect(self.stop_video)
        self.video.cancel.clicked.connect(lambda: self.stop_task(False))
        self.video.speed.currentIndexChanged.connect(self.speed_changed)
        self.video.slider.sliderReleased.connect(lambda: self.seek(self.video.slider.value()))
        self.video.slider.valueChanged.connect(self.slider_changed)
        self.video.timeline.itemDoubleClicked.connect(lambda _: self.jump(self.video.timeline.currentRow()))
        self.live.timeline.itemDoubleClicked.connect(lambda _: self.edit_from_live())
        self.live.edit.clicked.connect(lambda: self.navigate("editor"))
        self.video.edit.clicked.connect(lambda: self.navigate("editor"))
        self.emergency.clicked.connect(lambda: self.stop_task(self.running == "live" and not self.stopping))

    @property
    def running(self):
        return self.task.request.kind if self.task else ""

    def find_cameras(self):
        def enumerate_devices(_):
            from ..native import cameras
            return cameras()

        if not self.busy:
            self.background("cameras", enumerate_devices)

    def live_start(self):
        if self.running not in {"", "preview"} or self.busy or self.stopping:
            return
        if self.cfg.model != MOTION_ONLY and not self.can_replace():
            return
        cfg = replace(self.cfg, camera=self.live.camera.currentData())
        self.launch(Request("live", cfg))

    def pause_live(self):
        if self.running != "live":
            return
        paused = self.task.control.paused
        paused.value = int(not paused.value)
        if paused.value:
            self.clear_live_caption()
        self.live.pause.setText(" Tiếp tục đọc" if paused.value else " Tạm dừng đọc")
        self.live.pause.setIcon(icon("play" if paused.value else "pause", self.colors.ink))
        self.live.note.setText("Tạm dừng nhận diện. Camera và phép đo vẫn hoạt động." if paused.value else
                               "Đang đọc theo đoạn. Nói rõ rồi nghỉ một nhịp hoặc bấm Chốt câu.")
        self.sync_controls()

    def finalize_live(self):
        if self.running == "live" and self.live.finalize.isEnabled():
            self.task.control.boundary.value += 1
            self.live.note.setText("Đang kiểm tra đoạn vừa nói…")

    def choose_live_alternative(self, index):
        item = self.live.choice_for
        if (self.running != "live" or self.owner != "live" or not self.cues or self.stopping
                or self.draining or item is None or item is not self.cues[-1]):
            return
        text = self.live.quick_fix.itemData(index)
        if not text or text not in (item.original, *item.alternatives):
            return
        chosen = item.edit(item.start_ms, item.end_ms, text)
        self.cues[-1] = chosen
        self.dirty = True
        self.update_cues(len(self.cues) - 1)
        self.live.offer_choices(chosen)
        if not self.task.control.paused.value:
            self.live.feed.caption = text
            self.live.feed.update()
            self.live_caption_timer.start(5000)
        self.live.note.setText("Đã sửa dòng cuối. Vẫn có thể chọn lại bản gốc."
                               if chosen.edited else "Đã chọn lại lời gốc của mô hình.")

    def open_video(self):
        if self.running not in {"", "preview"} or self.busy or self.stopping:
            return
        patterns = " ".join("*" + suffix for suffix in DEMUXERS)
        path, _ = QFileDialog.getOpenFileName(self, "Chọn video có quyền phân tích", "", f"Video ({patterns})")
        if path:
            self.select_video(path)

    def select_video(self, path):
        if self.running not in {"", "preview"} or self.busy or self.stopping:
            return
        try:
            path = local_file(path)
            if path.suffix.lower() not in DEMUXERS:
                raise ValueError("Tệp video không thuộc định dạng được hỗ trợ.")
        except (OSError, ValueError) as exc:
            self.tell(str(exc), "error")
            return
        self.video_path, self.duration, self.position = str(path), 0, 0
        self.video.filename.setText(path.name)
        self.video.filename.setToolTip(safe_tip(path.name))
        self.video.total.setText("—:—")
        self.video.reset()
        self.video.progress.hide()
        with QSignalBlocker(self.video.slider):
            self.video.slider.setRange(0, 0)
        self.navigate("video")
        self.update_cues()
        self.preview_at(0, True)

    def preview_at(self, at, paused):
        if not self.video_path:
            return
        self.launch(Request("preview", self.cfg, self.video_path, int(at), paused,
                            self.video.speed.currentData()))

    def play(self):
        if self.running == "preview":
            if self.at_end:
                self.task.control.seek(0)
                self.at_end = False
                self.task.control.paused.value = 0
            else:
                self.task.control.paused.value = int(not self.task.control.paused.value)
            self.sync_controls()
        elif not self.running and self.video_path:
            self.preview_at(0 if self.at_end else self.position, False)

    def stop_video(self):
        if self.running == "preview":
            self.stop_task()
        self.position, self.at_end = 0, False
        with QSignalBlocker(self.video.slider):
            self.video.slider.setValue(0)
        self.video.reset()
        self.lab.reset()
        self.video.note.setText("Đã dừng phát. Bấm phát để xem lại từ đầu.")

    def speed_changed(self, *_):
        if self.running == "preview":
            self.task.control.speed.value = self.video.speed.currentData()

    def slider_changed(self, value):
        if self.video.slider.isSliderDown():
            self.video.clock.setText(timestamp(value))
        elif self.video.slider.isEnabled():
            self.seek(value)

    def seek(self, value, pause=False):
        if self.running not in {"", "preview"} or self.stopping or not self.video_path:
            return
        self.position, self.at_end = int(value), False
        self.video.chart.reset()
        self.lab.reset()
        if self.running == "preview":
            if pause:
                self.task.control.paused.value = 1
            self.task.control.seek(value)
            self.sync_controls()
        else:
            self.preview_at(value, True)

    def analyze(self):
        if not self.video_path or self.running not in {"", "preview"} or self.busy or self.stopping:
            return
        if self.cfg.model != MOTION_ONLY and not self.can_replace():
            return
        self.launch(Request("analyze", self.cfg, self.video_path))

    def jump(self, index):
        if (0 <= index < len(self.cues) and self.video_path and self.owner == self.video_path
                and self.running in {"", "preview"}):
            self.navigate("video")
            self.seek(self.cues[index].start_ms, pause=True)

    def display_caption(self, at):
        index = -1
        if self.video_path and self.video_path == self.owner and self.cues:
            index = bisect_right(self.cues, at, key=lambda cue: cue.start_ms) - 1
            if index >= 0 and at >= self.cues[index].end_ms:
                index = -1
        self.video.feed.caption = self.cues[index].text if index >= 0 else ""
        if self.video.timeline.currentRow() != index:
            self.video.timeline.setCurrentRow(index)
        self.video.feed.update()

    def edit_from_live(self):
        self.editor.grid.selectRow(self.live.timeline.currentRow())
        self.navigate("editor")

    def clear_live_caption(self):
        self.live_caption_timer.stop()
        self.live.feed.caption = ""
        self.live.feed.update()

    def clear_live_result(self):
        self.clear_live_caption()
        self.live.offer_choices(None)

    def launch(self, spec: Request):
        if self.task:
            if self.running == "preview":
                self.stop_task()
                self.deferred = spec
            return
        self.stopping = self.at_end = self.draining = self.motion_fallback = False
        self.notice.hide()
        self.backend = self.loaded_name = ""
        try:
            self.task = Task(spec)
        except (OSError, RuntimeError, ValueError, MemoryError) as exc:
            self.tell(f"Không thể tạo tiến trình xử lý. {exc}", "error")
            self.sync_controls()
            return
        if spec.kind != "verify":
            self.perf.reset_stream()
            self.lab.reset()
            view = self.live if spec.kind == "live" else self.video
            view.reset()
            view.note.setText("Đang khởi tạo bộ theo dõi…")
            if spec.kind != "preview" and spec.settings.model != MOTION_ONLY:
                # Retain the editor's previous draft until a valid new cue actually arrives.
                self.awaiting_cues = True
                view.set_cues([], "Đang chờ đoạn có lời đầu tiên của phiên mới.")
            if spec.kind == "live":
                self.live.pause.setText(" Tạm dừng đọc")
                self.live.pause.setIcon(icon("pause", self.colors.ink))
            else:
                self.video.progress.setVisible(spec.kind == "analyze")
                self.video.progress.setValue(0)
                self.position = spec.start_ms
        else:
            self.models.status.setText("Đang kiểm tra SHA-256, bộ token và tensor…")
        self.sync_controls()

    def stop_task(self, graceful=False):
        self.deferred = None
        if self.task:
            self.stopping = True
            self.task.stop(graceful and self.running == "live" and
                           (self.task.control.camera.value or self.draining))
            self.sync_controls()

    def sync_controls(self):
        active, busy = self.running, bool(self.busy)
        preview, live, analyzing = active == "preview", active == "live", active == "analyze"
        if hasattr(self, "heartbeat"):
            self.heartbeat.setInterval(16 if live or preview else 33 if active else 120)
        ready = not busy and not self.stopping
        can_open = ready and (not active or preview)
        has_file = bool(self.video_path)
        for widget in (self.home.video, self.video.open, self.live.camera, self.live.start, self.live.refresh):
            widget.setEnabled(can_open)
        for view in (self.live, self.video):
            view.quick_model.setEnabled(can_open)
            view.short_phrases.setEnabled(can_open and self.cfg.model != MOTION_ONLY)
        self.live.stop.setEnabled(live and not self.stopping)
        self.live.pause.setEnabled(live and self.cfg.model != MOTION_ONLY and not self.motion_fallback
                                   and not self.stopping and not self.draining)
        self.live.finalize.setEnabled(bool(live and self.live.pause.isEnabled() and self.task.control.camera.value
                                           and not self.task.control.paused.value))
        self.live.quick_fix.setEnabled(live and not self.draining and not self.stopping and not self.motion_fallback)
        self.video.start.setEnabled(can_open and has_file)
        for widget in (self.video.play, self.video.stop, self.video.speed):
            widget.setEnabled(bool(has_file and can_open))
        self.video.slider.setEnabled(bool(can_open and has_file and self.duration > 0))
        self.video.cancel.setEnabled(analyzing and not self.stopping)
        playing = preview and not self.task.control.paused.value
        self.video.play.setIcon(icon("pause" if playing else "play", self.colors.ink))
        self.video.play.setToolTip("Tạm dừng" if playing else "Phát")
        self.emergency.setVisible(bool(active))
        self.emergency.setText(" Ngắt ngay" if self.stopping else " Tắt camera" if live else
                               " Dừng phát" if preview else " Hủy tác vụ")
        self.models.lock(bool(active) or busy)
        self.preferences.save.setEnabled(can_open)
        self.diagnostics.scan.setEnabled(not busy)
        self.editor.locked = self.history.locked = live or analyzing or self.stopping
        self.editor.selection()
        self.history.selection()
        self.refresh_status()

    def refresh_status(self):
        state = {"live": "Đang mở camera", "verify": "Kiểm tra mô hình", "preview": "Xem video",
                 "analyze": "Đang phân tích"}.get(self.running, "Chờ nguồn")
        if self.draining and self.running:
            state = "Đang xử lý đoạn cuối"
        if self.stopping and not self.draining:
            state = "Đang dừng…"
        if self.running == "live" and self.task.control.camera.value:
            state = "●  Camera đang bật"
            set_role(self.status, "warning")
        else:
            if self.busy and not self.running:
                state = {"scan": "Đang kiểm tra…", "cameras": "Đọc thiết bị…", "files": "Xử lý tệp…"}[self.busy]
            set_role(self.status, "badge")
        self.status.setText(state)
        self.perf.state.setText(f"{state}   ·   {self.loaded_name or 'Chưa nạp VSR'}   ·   "
                                f"{self.backend or 'Chưa suy luận'}")

    def on_worker(self, msg):
        event, kind = msg["type"], self.running
        view = self.live if kind == "live" else self.video
        if kind == "live" and event in {"error", "model_error", "draining"}:
            self.clear_live_result()
        if event == "error":
            self.tell(msg["message"], "error")
            if kind == "verify":
                self.models.status.setText("Không nạp được. Xem thông báo lỗi.")
            else:
                view.note.setText("Tác vụ gặp lỗi. Có thể thử lại với nguồn khác hoặc CPU.")
        elif event in ("model_error", "warning"):
            self.tell(msg["message"], "warning")
            if event == "model_error":
                self.motion_fallback = True
                self.loaded_name = self.backend = ""
                view.mode.setText("Không tạo chữ  ·  Lỗi mô hình")
                set_role(view.mode, "warning")
                if kind == "live":
                    view.note.setText("Đã ngừng tạo chữ. Tắt camera và kiểm tra lỗi nhận diện.")
                self.sync_controls()
        elif event == "verified":
            self.models.status.setText("Đúng SHA-256 · Đã nạp thử và giải phóng · " + msg["backend"])
            self.tell(msg["notice"] or "Đã kiểm tra trọng số, vocabulary và giao diện tensor.",
                      "warning" if msg["notice"] else "good")
        elif event == "ready":
            if kind == "live":
                view.note.setText("Đang kết nối camera…")
            elif kind == "preview":
                view.note.setText("Phát không âm thanh. Bấm Phân tích từ đầu để xử lý toàn bộ video.")
            else:
                view.note.setText("Đang phân tích ảnh theo mốc thời gian…")
            view.mode.setText(self.mode_text if msg["recognition"] and not self.motion_fallback else
                              "Xem trước  ·  Chưa phân tích" if kind == "preview" else "Chỉ đo môi  ·  Không tạo chữ")
            set_role(view.mode, "warning" if self.motion_fallback or self.cfg.model == MOTION_ONLY else "hint")
            if not msg["tracking"]:
                view.mode.setText("Chỉ xem hình")
        elif event == "camera":
            self.draining = not msg["active"]
            if not msg["active"]:
                self.clear_live_result()
                view.note.setText("Camera đã tắt. Đang hoàn tất tác vụ.")
            elif self.motion_fallback:
                view.note.setText("Đã ngừng tạo chữ. Tắt camera và kiểm tra lỗi nhận diện.")
            elif self.cfg.model == MOTION_ONLY:
                view.note.setText("Chỉ đo môi. Tắt camera rồi chọn ngôn ngữ để tạo phụ đề.")
            else:
                view.note.setText("Không thu âm hay ghi hình. Nói rõ rồi nghỉ một nhịp hoặc bấm Chốt câu.")
            self.sync_controls()
        elif (event == "boundary" and kind == "live" and not self.task.control.paused.value
              and not self.stopping and not self.draining):
            if msg["submitted"]:
                view.note.setText("Đang đọc đoạn vừa chốt…")
            elif msg["valid"]:
                view.note.setText("Hàng đợi đầy. Hãy chờ kết quả trước khi nói tiếp.")
            elif msg.get("processing") or msg.get("recent"):
                view.note.setText("Đoạn trước đã được chốt. Có thể nói câu tiếp theo.")
            else:
                view.note.setText("Chưa có đoạn mới đủ rõ để chốt. Kiểm tra vùng môi và nói chậm hơn.")
        elif event == "media":
            self.duration = msg["duration_ms"] or 0
            with QSignalBlocker(self.video.slider):
                self.video.slider.setRange(0, self.duration)
            self.video.total.setText(timestamp(self.duration)[:-4] if self.duration else "—:—")
            spec = f"{msg['width']}×{msg['height']}  ·  {number(msg['fps'], ' FPS')}  ·  {msg['codec'].upper()}"
            self.video.filename.setText(f"{Path(self.video_path).name}   ·   {spec}")
            self.video.progress.setRange(0, 1000 if self.duration else 0)
            self.sync_controls()
        elif event == "loading":
            view.mode.setText("Đang nạp " + msg["name"] + "…")
            if kind == "live":
                self.status.setText("Đang nạp mô hình")
                view.note.setText("Đang chuẩn bị mô hình trước khi mở camera…")
        elif event == "loaded":
            self.loaded_name, self.backend = msg["name"], msg["backend"]
            if kind == "live":
                view.note.setText("Đang mở camera…")
            view.mode.setText(f"{self.mode_text}   ·   {self.backend}")
            self.refresh_status()
        elif event == "result":
            # An already submitted segment may finish after the tracker has failed.
            # Keep the text in the timeline but leave the error visible.
            if not self.motion_fallback:
                self.backend = msg["backend"]
                self.refresh_status()
                view.mode.setText(f"{self.mode_text}   ·   {self.backend}   ·   {msg['latency_ms']:.0f} ms")
            self.perf.display_values(msg)
            if msg["cue"] and not self.task.control.abort.value:
                cue = Cue(**msg["cue"])
                first = self.awaiting_cues
                if first:
                    self.cues = []
                    self.owner = "live" if kind == "live" else self.task.request.path
                    self.awaiting_cues = False
                self.cues.append(cue)
                self.dirty = True
                self.update_cues(append=not first)
                if kind == "live" and not self.draining and not self.stopping and not self.motion_fallback:
                    self.live.offer_choices(cue)
                    if self.task.control.paused.value:
                        return
                    self.live.feed.caption = cue.text
                    self.live.feed.update()
                    self.live_caption_timer.start(5000)
                    if cue.alternatives:
                        options = "   ·   ".join(f"“{word[:55]}”" for word in cue.alternatives)
                        self.live.note.setText(f"Cần xem lại “{cue.text[:55]}”. Có thể là " + options)
                    elif cue.needs_review:
                        self.live.note.setText("Cần xem lại. Hãy kiểm tra ngôn ngữ và thử nói lại chậm hơn.")
                    else:
                        self.live.note.setText("Đã có bản đọc. Hãy kiểm tra lại lời.")
            elif kind == "live":
                self.clear_live_result()
                if (not self.task.control.paused.value and not self.draining and not self.stopping
                        and not self.motion_fallback):
                    self.live.note.setText("Chưa đọc được chữ từ đoạn vừa rồi. Nhìn thẳng và nói rõ hơn.")
        elif event == "draining":
            self.draining = True
            view.note.setText("Đang giải mã các đoạn cuối…")
            self.sync_controls()
        elif event == "eof":
            self.at_end = True
            self.sync_controls()
        elif event == "done" and kind in {"live", "analyze"}:
            if not msg["cancelled"] and kind == "analyze":
                self.video.progress.setRange(0, 1000)
                self.video.progress.setValue(1000)
                self.at_end = True
                if self.duration:
                    with QSignalBlocker(self.video.slider):
                        self.video.slider.setValue(self.duration)
            self.perf.display_values(msg)
            summary = (f"{'Đã hủy' if msg['cancelled'] else 'Đã xong'}   ·   "
                       f"{msg['usable']} / {msg['processed']} hình đủ điều kiện   ·   "
                       f"{msg['cues']} đoạn có chữ   ·   {msg['elapsed']:.1f} s")
            view.note.setText(summary)
            if (not msg["cancelled"] and not msg["cues"] and self.cfg.model != MOTION_ONLY
                    and not self.motion_fallback):
                view.empty.setText("Không có đoạn tạo được lời. Xem chất lượng theo dõi và cấu hình mô hình.")

    def finish_pending_cues(self):
        if self.awaiting_cues:
            self.awaiting_cues = False
            view = self.live if self.running == "live" else self.video
            if self.cues:
                self.update_cues()
                view.note.setText(view.note.text() + " Đã giữ lại bản phụ đề trước.")
            else:
                view.empty.setText("Phiên này chưa tạo được lời. Kiểm tra nguồn hình và mô hình.")

    def pump_worker(self):
        if not self.task:
            return
        worker = self.task
        for message in worker.poll():
            self.on_worker(message)
        frame = worker.frames.read()
        if frame and not worker.control.abort.value:
            if self.running == "live":
                self.live.preview(frame)
            else:
                self.video.preview(frame)
                self.position = round(frame.info["at"])
                if self.running == "preview":
                    self.display_caption(self.position)
                if not self.video.slider.isSliderDown() and not worker.done:
                    with QSignalBlocker(self.video.slider):
                        self.video.slider.setValue(self.position)
                if self.running == "analyze" and self.duration:
                    progress = min(999, round(self.position * 1000 / self.duration))
                    if not worker.done and not self.draining:
                        self.video.progress.setValue(progress)
                        self.video.note.setText(f"Đang phân tích   ·   {progress / 10:.1f} %   ·   "
                                                f"{frame.info['processed']} hình đã xử lý")
            self.lab.preview(frame)
            self.perf.display_values(frame.info)
        if worker.closed:
            kind = self.running
            if worker.forced or (worker.control.abort.value and not worker.done):
                if kind == "verify":
                    self.models.status.setText("Đã hủy kiểm tra.")
                elif kind in {"analyze", "live"}:
                    view = self.live if kind == "live" else self.video
                    view.note.setText("Đã dừng. Các đoạn chưa giải mã có thể bị thiếu.")
            self.finish_pending_cues()
            if kind == "live":
                final_notice = self.live.note.text()
                self.clear_live_caption()
                self.live.reset()
                self.live.note.setText(final_notice)
                self.lab.reset()
            self.task = None
            self.stopping = self.draining = self.motion_fallback = False
            self.loaded_name = self.backend = ""
            self.sync_controls()
            if self.deferred:
                spec = self.deferred
                self.deferred = None
                self.launch(spec)
