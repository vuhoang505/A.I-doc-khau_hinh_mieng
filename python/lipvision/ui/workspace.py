"""Dashboard, source workspaces, motion laboratory and performance instruments."""
from __future__ import annotations

from time import monotonic
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QGridLayout, QListWidget, QListWidgetItem, QProgressBar,
                               QSizePolicy, QSlider, QWidget)

from .widgets import (Chart, Feed, Metric, SignalArt, button, column, combo, glyph,
                      label, number, panel, row, rule, safe_tip, set_role, HORIZONTAL)
from ..subtitles import Cue, timestamp
from ..transport import Preview


class Overview(QWidget):
    def __init__(self):
        super().__init__()
        root = column(self, gap=16)
        intro, box = panel(24, 10)
        content = row(gap=20)
        box.addLayout(content)
        copy = column(gap=10)
        copy.addWidget(label("VISUAL SPEECH RECOGNITION", "eyebrow"))
        copy.addWidget(label("Đọc khẩu hình từ hình ảnh", "hero", True))
        copy.addWidget(label("Theo dõi chuyển động môi và tạo bản nháp phụ đề từ video hoặc camera. "
                             "Hình ảnh được xử lý ngay trên máy.", "muted", True))
        copy.addSpacing(6)
        controls = row()
        self.video = button("Mở video", "folder", "primary")
        self.live = button("Đến camera", "camera")
        controls.addWidget(self.video)
        controls.addWidget(self.live)
        controls.addStretch()
        copy.addLayout(controls)
        content.addLayout(copy, 3)
        self.art = SignalArt()
        content.addWidget(self.art, 2)
        root.addWidget(intro)

        pair = row(gap=16)
        model, box = panel()
        title = row()
        title.addWidget(glyph("model", 22))
        title.addWidget(label("Mô hình nhận diện", "heading"))
        title.addStretch()
        self.manage = button("Quản lý", "arrow", "flat")
        title.addWidget(self.manage)
        box.addLayout(title)
        self.model = label("—", "accent", True)
        self.state = label("", "hint", True)
        box.addWidget(self.model)
        box.addWidget(self.state)
        box.addStretch()
        pair.addWidget(model, 1)
        result, box = panel()
        title = row()
        title.addWidget(glyph("text", 22))
        title.addWidget(label("Phụ đề phiên này", "heading"))
        title.addStretch()
        self.editor = button("Mở trình sửa", "arrow", "flat")
        title.addWidget(self.editor)
        box.addLayout(title)
        self.total = label("Chưa có đoạn", "accent")
        self.recent = label("Kết quả sẽ xuất hiện sau khi phân tích.", "hint", True)
        box.addWidget(self.total)
        box.addWidget(self.recent)
        box.addStretch()
        pair.addWidget(result, 1)
        root.addLayout(pair)

        guide, box = panel(gap=12)
        title = row()
        title.addWidget(glyph("eye", 22))
        title.addWidget(label("Để có hình ảnh rõ hơn", "heading"))
        title.addStretch()
        box.addLayout(title)
        box.addWidget(label("Giữ một người trong khung, nhìn gần thẳng vào ống kính và chiếu sáng đều vùng mặt. "
                            "Ưu tiên nguồn từ 25 hình/giây. Chỉ dùng nội dung bạn có quyền xử lý.", "muted", True))
        box.addWidget(rule())
        box.addWidget(label("Bản đọc môi có thể sai. Nhiều âm vị và thanh điệu có khẩu hình giống nhau. "
                            "Hãy kiểm tra lại lời và thời gian trước khi sử dụng.", "hint", True))
        root.addWidget(guide)
        root.addStretch()


class SourceView(QWidget):
    def __init__(self, live: bool):
        super().__init__()
        self.live = live
        root = column(self, gap=12)
        controls = row(gap=8)
        if live:
            self.camera = combo()
            self.camera.setMinimumWidth(145)
            self.camera.setAccessibleName("Chọn camera")
            self.refresh = button("", "refresh", hint="Đọc lại danh sách camera")
            self.start = button("Bật camera", "camera", "primary")
            self.pause = button("Tạm dừng đọc", "pause")
            self.stop = button("Tắt camera", "stop", "danger")
            controls.addWidget(self.camera, 1)
            controls.addWidget(self.refresh)
            controls.addWidget(self.start)
            controls.addWidget(self.pause)
            controls.addWidget(self.stop)
        else:
            self.open = button("Mở video", "folder")
            self.filename = label("Chưa chọn tệp", "muted")
            self.filename.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            self.start = button("Phân tích từ đầu", "lab", "primary")
            self.cancel = button("Hủy", "close", "danger")
            controls.addWidget(self.open)
            controls.addWidget(self.filename, 1)
            controls.addWidget(self.start)
            controls.addWidget(self.cancel)
        root.addLayout(controls)

        language = row(gap=12)
        language.addWidget(label("Nhận diện", "heading"))
        self.quick_model = combo()
        self.quick_model.setAccessibleName("Ngôn ngữ và mô hình nhận diện")
        self.quick_model.setToolTip("Chọn ngôn ngữ trước khi bật camera hoặc phân tích video. "
                                    "Lựa chọn được lưu trên máy.")
        language.addWidget(self.quick_model, 1)
        self.short_phrases = QCheckBox("Câu ngắn")
        self.short_phrases.setToolTip("Giữ cả đoạn nói ngắn. Với CTC, tiếng Việt dùng thêm ngữ cảnh, "
                                      "tiếng Anh thử nhiều nhịp nói. Có thể tăng thời gian xử lý.")
        language.addWidget(self.short_phrases)
        if live:
            self.finalize = button("Chốt câu", "check", hint="Gửi đoạn vừa nói để đọc ngay, vẫn giữ camera bật")
            language.addWidget(self.finalize)
        root.addLayout(language)

        self.note = label("Chỉ bật camera khi có sự đồng ý. Nhìn thẳng, nói rõ rồi nghỉ một nhịp hoặc bấm Chốt câu."
                          if live else "Phát để xem trước. Phân tích tạo phụ đề cho toàn bộ tệp, không dùng âm thanh.",
                          "detail", True)
        if live:
            # Keep current feedback in the viewport even if the timeline is below the fold.
            review = row(gap=8)
            self.note.setMinimumHeight(36)
            review.addWidget(self.note, 1)
            self.choice_for = None
            self.quick_fix = combo()
            self.quick_fix.setAccessibleName("Đổi cách đọc của dòng vừa nhận")
            self.quick_fix.setToolTip("Chọn phương án khác cho dòng mới nhất. Lời gốc vẫn được giữ.")
            self.quick_fix.setFixedWidth(192)
            self.quick_fix.hide()
            review.addWidget(self.quick_fix)
            root.addLayout(review)

        center = row(gap=12)
        left, box = panel(pad=12, gap=9)
        title = row()
        self.source_title = label("CAMERA" if live else "VIDEO", "eyebrow")
        self.stats = label("— FPS", "mono")
        self.quality = label("Chưa có nguồn", "detail")
        title.addWidget(self.source_title)
        title.addStretch()
        title.addWidget(self.stats)
        box.addLayout(title)
        self.feed = Feed(empty="Camera đang tắt" if live else "Chọn video để xem trước",
                         glyph_name="camera" if live else "video")
        box.addWidget(self.feed, 1)
        bottom = row()
        bottom.addWidget(self.quality, 1)
        self.clock = label("00:00:00.000", "mono")
        bottom.addWidget(self.clock)
        box.addLayout(bottom)
        center.addWidget(left, 7)
        right = column(gap=12)
        mouth, box = panel(pad=12, gap=7)
        title = row()
        title.addWidget(label("Vùng khẩu hình", "heading"))
        title.addStretch()
        title.addWidget(label("88 × 88", "mono"))
        box.addLayout(title)
        self.mouth = Feed(True, "Chờ khuôn mặt", "logo")
        box.addWidget(self.mouth, 1)
        self.movement = label("Chưa đo chuyển động", "hint")
        box.addWidget(self.movement)
        right.addWidget(mouth, 6)
        plot, box = panel(pad=12, gap=5)
        self.plot = plot
        title = row()
        title.addWidget(label("Độ mở tương đối", "hint"))
        title.addStretch()
        self.mar = label("MAR  —", "accent")
        title.addWidget(self.mar)
        box.addLayout(title)
        self.chart = Chart()
        box.addWidget(self.chart, 1)
        right.addWidget(plot, 4)
        center.addLayout(right, 3)
        root.addLayout(center, 5)

        if not live:
            player = row(gap=9)
            self.play = button("", "play", hint="Phát hoặc tạm dừng")
            self.stop = button("", "stop", hint="Dừng phát và về đầu")
            self.play.setFixedWidth(40)
            self.stop.setFixedWidth(40)
            self.slider = QSlider(HORIZONTAL)
            self.slider.setRange(0, 0)
            self.slider.setAccessibleName("Vị trí phát video")
            self.total = label("—:—", "mono")
            self.speed = combo({k: f"{k:g}×" for k in (0.25, 0.5, 1.0, 1.5, 2.0, 3.0)})
            self.speed.setAccessibleName("Tốc độ phát")
            self.speed.setFixedWidth(85)
            self.speed.setCurrentIndex(2)
            player.addWidget(self.play)
            player.addWidget(self.stop)
            player.addWidget(self.slider, 1)
            player.addWidget(self.total)
            player.addWidget(self.speed)
            root.addLayout(player)
            self.progress = QProgressBar()
            self.progress.setRange(0, 1000)
            self.progress.setValue(0)
            self.progress.setTextVisible(False)
            self.progress.hide()
            root.addWidget(self.progress)

        transcript, box = panel(pad=12, gap=5)
        topline = row(gap=8)
        self.mode = label("", "hint")
        self.mode.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        topline.addWidget(label("Dòng thời gian", "heading"))
        topline.addWidget(self.mode, 1)
        self.edit = button("Sửa phụ đề", "edit", "flat")
        topline.addWidget(self.edit)
        box.addLayout(topline)
        self.timeline = QListWidget()
        self.timeline.setMinimumHeight(77)
        self.timeline.setMaximumHeight(190)
        self.timeline.setToolTip("Nhấp đúp để xem đoạn hoặc mở trình biên tập.")
        self.timeline.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.empty = label("Chưa có phụ đề", "hint", True)
        self.empty.setMinimumHeight(52)
        box.addWidget(self.empty)
        box.addWidget(self.timeline)
        self.timeline.hide()
        root.addWidget(transcript, 1)
        if not live:
            root.addWidget(self.note)

    def preview(self, sample: Preview):
        info, track = sample.info, sample.info["tracking"]
        self.feed.draw(sample)
        self.mouth.draw(sample)
        self.quality.setText(track["quality"])
        set_role(self.quality, "good" if track["usable"] else "warning")
        self.clock.setText(timestamp(info["at"]))
        self.stats.setText(f"{number(info['processing_fps'])} FPS  ·  {number(info['tracking_ms'], ' ms', 0)}")
        self.reading_status(info)
        self.chart.append(info["at"], track.get("ratio"))
        self.mar.setText("MAR  " + number(track.get("ratio"), places=3))

    def reading_status(self, info):
        track = info["tracking"]
        active = False
        if self.live and info.get("decoding"):
            message, active = "Đang đọc khẩu hình…", True
        elif self.live and info.get("pending"):
            message, active = "Đã gửi đoạn để đọc", True
        elif self.live and info.get("phrase_ms") is not None and track["usable"]:
            message = ("Chờ ngắt câu" if info.get("quiet_ms") else "Đang nhận hình")
            message += f"  ·  {info['phrase_ms'] / 1000:.1f} s"
            active = True
        elif track["moving"]:
            message, active = "Môi đang chuyển động", True
        else:
            message = "Chưa thấy chuyển động" if track["usable"] else "Chưa đủ dữ liệu"
        self.movement.setText(message)
        set_role(self.movement, "accent" if active else "hint")

    def offer_choices(self, cue: Cue | None):
        if not self.live:
            return
        # Never repurpose an open popup for the next recognition result.
        self.choice_for = None
        self.quick_fix.hidePopup()
        self.quick_fix.clear()
        self.choice_for = cue if cue and cue.alternatives else None
        self.quick_fix.setVisible(self.choice_for is not None)
        if self.choice_for is None:
            return
        self.quick_fix.addItem("Đổi cách đọc…")
        for word in (cue.original, *cue.alternatives):
            if word != cue.text:
                self.quick_fix.addItem(("Gốc · " if word == cue.original else "") + word, word)
                self.quick_fix.setItemData(self.quick_fix.count() - 1, safe_tip(word), Qt.ItemDataRole.ToolTipRole)

    def reset(self):
        self.offer_choices(None)
        self.feed.reset()
        self.mouth.reset()
        self.chart.reset()
        self.stats.setText("— FPS")
        self.mar.setText("MAR  —")
        self.clock.setText("00:00:00.000")
        self.quality.setText("Chưa có nguồn")
        set_role(self.quality, "detail")
        self.movement.setText("Chưa đo chuyển động")
        set_role(self.movement, "hint")

    def set_cues(self, cues: list[Cue], empty: str, append=False):
        self.empty.setText(empty)
        self.empty.setVisible(not cues)
        self.timeline.setVisible(bool(cues))
        if not append or self.timeline.count() != len(cues) - 1:
            self.timeline.clear()
        for cue in cues[self.timeline.count():]:
            state = "Đã sửa   ·   " if cue.edited else "Cần xem lại   ·   " if cue.needs_review else ""
            item = QListWidgetItem(f"{timestamp(cue.start_ms)}    {state}{cue.text.replace(chr(10), ' ')}")
            other = ("\nGốc   " + cue.original) if cue.edited else ""
            options = [word for word in cue.alternatives if word != cue.text]
            if options:
                other += "\nPhương án khác   " + "   ·   ".join(options)
            item.setToolTip(safe_tip(f"{timestamp(cue.start_ms)} – {timestamp(cue.end_ms)}\n{cue.text}{other}"))
            self.timeline.addItem(item)
        if cues:
            self.timeline.scrollToBottom()


MOTION_FIELDS = {
    "ratio": ("MAR", "Độ mở / chiều rộng", "", 3),
    "opening": ("Độ mở môi", "Khoảng cách mốc 13–14", " px", 1),
    "width": ("Chiều rộng", "Khoảng cách mốc 61–291", " px", 1),
    "velocity": ("Vận tốc", "Biến thiên MAR", " /s", 2),
    "acceleration": ("Gia tốc", "Biến thiên vận tốc", " /s²", 1),
    "jitter": ("Độ rung mốc", "Thấp hơn là ổn định hơn", " %", 2),
    "yaw": ("Quay trái / phải", "Yaw ước lượng", "°", 1),
    "pitch": ("Cúi / ngẩng", "Pitch ước lượng", "°", 1),
    "roll": ("Độ nghiêng", "Trục nối hai mắt", "°", 1),
}


class Laboratory(QWidget):
    def __init__(self):
        super().__init__()
        root = column(self, gap=13)
        controls = row()
        self.state = label("Chọn nguồn để bắt đầu đo.", "muted", True)
        controls.addWidget(self.state, 1)
        self.live = button("Camera", "camera")
        self.video = button("Video", "video")
        controls.addWidget(self.live)
        controls.addWidget(self.video)
        root.addLayout(controls)
        preview = row(gap=12)
        sample, box = panel(13)
        box.addWidget(label("Vùng môi đã căn chỉnh", "heading"))
        self.mouth = Feed(True, "Chờ khuôn mặt", "logo")
        box.addWidget(self.mouth, 1)
        self.detail = label("Chưa có tín hiệu", "detail", True)
        box.addWidget(self.detail)
        preview.addWidget(sample, 2)
        display, box = panel(16)
        box.addWidget(label("Chuyển động môi  ·  MAR", "heading"))
        self.chart = Chart()
        box.addWidget(self.chart, 1)
        self.display = display
        preview.addWidget(display, 5)
        root.addLayout(preview, 1)
        grid = QGridLayout()
        grid.setSpacing(11)
        self.metrics = {}
        for i, (key, (title, note, _, _)) in enumerate(MOTION_FIELDS.items()):
            widget = self.metrics[key] = Metric(title, note)
            grid.addWidget(widget, i // 3, i % 3)
        root.addLayout(grid)
        root.addWidget(label("Độ mở và chiều rộng đo trên ảnh xử lý. Đạo hàm và độ rung được tính từ các mốc. "
                             "Tư thế và chất lượng theo dõi là ước lượng.", "hint", True))

    def preview(self, sample: Preview):
        track = sample.info["tracking"]
        self.state.setText(track["quality"] + ("  ·  Có chuyển động" if track["moving"] else ""))
        self.mouth.draw(sample)
        self.detail.setText(f"Độ sáng {number(track.get('brightness'), places=0)} / 255"
                            f"   ·   Nét {number(track.get('edge'), places=0)}")
        self.chart.append(sample.info["at"], track.get("ratio"))
        for key, (_, _, unit, decimals) in MOTION_FIELDS.items():
            self.metrics[key].set(number(track.get(key), unit, decimals))

    def reset(self):
        self.mouth.reset()
        self.chart.reset()
        self.detail.setText("Chưa có tín hiệu")
        self.state.setText("Chọn nguồn để bắt đầu đo.")
        for widget in self.metrics.values():
            widget.set("—")


PERF_FIELDS = (
    ("cpu", "CPU hệ thống", "%", 1), ("ram", "RAM hệ thống", "%", 1), ("rss", "RAM ứng dụng", " MiB", 0),
    ("gpu", "GPU NVIDIA", "%", 0), ("vram_used", "VRAM NVIDIA", " MiB", 0),
    ("available", "RAM còn trống", " MiB", 0), ("camera_fps", "FPS camera", "", 1),
    ("processing_fps", "FPS xử lý", "", 1), ("tracking_ms", "Theo dõi", " ms", 1),
    ("frame_ms", "Độ trễ khung", " ms", 0), ("latency_ms", "Suy luận", " ms", 0),
    ("end_to_end_ms", "Cuối đoạn → chữ", " ms", 0), ("queue", "Hàng đợi hình", " / 3", 0),
    ("dropped", "Khung đã bỏ", "", 0), ("pending", "Đoạn đang chờ", " / 2", 0),
)


class Performance(QWidget):
    def __init__(self):
        super().__init__()
        root = column(self, gap=12)
        self.state = label("Chưa có tác vụ", "accent", True)
        self.card = label("GPU và VRAM chỉ hiển thị khi NVML cung cấp dữ liệu.", "hint", True)
        root.addWidget(self.state)
        grid = QGridLayout()
        grid.setSpacing(10)
        self.metrics = {}
        for i, (key, title, _, _) in enumerate(PERF_FIELDS):
            widget = self.metrics[key] = Metric(title)
            grid.addWidget(widget, i // 3, i % 3)
        root.addLayout(grid)
        self.extra = label("", "hint", True)
        root.addWidget(self.extra)
        root.addWidget(self.card)
        graph, box = panel(12)
        box.addWidget(label("Tốc độ xử lý  ·  FPS", "heading"))
        self.chart = Chart("FPS", 15_000)
        box.addWidget(self.chart, 1)
        self.display = graph
        root.addWidget(graph, 1)

    def display_values(self, data):
        for key, _, unit, decimals in PERF_FIELDS:
            if key in data:
                self.metrics[key].set(number(data[key], unit, decimals))
        if "processing_fps" in data:
            self.chart.append(monotonic() * 1000, data["processing_fps"])
        if "gpu_name" in data:
            for key in ("gpu", "vram_used"):
                if key not in data:
                    self.metrics[key].set("—")
            name = data["gpu_name"] or "Không có NVML"
            self.card.setText(f"{name}   ·   VRAM tổng {number(data.get('vram_total'), ' MiB', 0)}. "
                              "Tải toàn card, không riêng mô hình.")
        if "processed" in data:
            skipped = data.get("preview_skipped", 0)
            self.extra.setText(f"Đã xử lý {data['processed']} hình   ·   Đủ điều kiện {data.get('usable', 0)}"
                               f"   ·   Loại khi lấy mẫu {data.get('sampled_out', 0)}"
                               f"   ·   Bỏ do quá tải {data.get('dropped_segments', 0)} đoạn"
                               + (f"   ·   Tua nhanh bỏ {skipped} hình" if skipped else ""))

    def reset_stream(self):
        for key, *_ in PERF_FIELDS[6:]:
            self.metrics[key].set("—")
        self.extra.clear()
        self.chart.reset()
