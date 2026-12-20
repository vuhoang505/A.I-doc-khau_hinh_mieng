"""Model selection, settings and local diagnostics."""
from __future__ import annotations

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QFormLayout, QGridLayout, QLineEdit,
                               QProgressBar, QHeaderView, QWidget)

from .widgets import (button, choose, column, combo, glyph, label, panel, row, rule, set_role,
                      table, table_row)
from ..registry import Catalogue, EN_ID, FACE, MOTION_ONLY, ModelError, VI_ID
from ..settings import BACKENDS, DECODERS, FPS, LANGUAGES, QUALITY, RESOLUTIONS, THEMES, Settings


def locale(code: str) -> str:
    return LANGUAGES.get(code, code.upper())


def model_choices(catalogue: Catalogue) -> dict:
    order = {VI_ID: 0, EN_ID: 1}
    models = sorted(catalogue.models.values(), key=lambda m: order.get(m.id, 2))
    return {**{m.id: f"{locale(m.language)}  ·  {m.name}" for m in models},
            MOTION_ONLY: "Chỉ đo môi  ·  Không tạo chữ"}


def set_cameras(widget, cameras: list[str], index: int):
    with QSignalBlocker(widget):
        widget.clear()
        for i in range(max(5, len(cameras), index + 1)):
            text = cameras[i] if i < len(cameras) else "Chỉ số thủ công"
            widget.addItem(f"{i}  ·  {text}", i)
        choose(widget, index)


class ModelManager(QWidget):
    def __init__(self, catalogue: Catalogue):
        super().__init__()
        root = column(self, gap=15)
        self.catalogue = catalogue
        top, box = panel()
        line = row()
        line.addWidget(glyph("model", 23))
        line.addWidget(label("Mô hình đọc khẩu hình", "heading"))
        line.addStretch()
        self.active = label("", "badge")
        line.addWidget(self.active)
        box.addLayout(line)
        controls = row()
        self.select = combo(model_choices(catalogue))
        self.select.setAccessibleName("Mô hình đang xem")
        self.apply = button("Sử dụng", "check", "primary")
        controls.addWidget(self.select, 1)
        controls.addWidget(self.apply)
        box.addLayout(controls)
        self.details = label("", "hint", True)
        self.status = label("", "accent", True)
        self.license = label("", "warning", True)
        self.source = label("", "detail", True)
        box.addWidget(self.details)
        box.addWidget(self.status)
        box.addWidget(self.license)
        box.addWidget(self.source)
        bar = row()
        self.download = button("Tải mô hình", "download")
        self.import_file = button("Nhập tệp", "folder")
        self.verify = button("Kiểm tra và nạp thử", "diag")
        for widget in (self.download, self.import_file, self.verify):
            bar.addWidget(widget)
        bar.addStretch()
        box.addLayout(bar)
        root.addWidget(top)
        self.transfer = QWidget()
        transfer = row(self.transfer)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress_text = label("", "mono")
        self.stop_transfer = button("Hủy", "close", "danger")
        transfer.addWidget(self.progress_text)
        transfer.addWidget(self.progress, 1)
        transfer.addWidget(self.stop_transfer)
        self.transfer.hide()
        root.addWidget(self.transfer)
        face, box = panel()
        title = row()
        title.addWidget(glyph("eye", 22))
        title.addWidget(label("MediaPipe Face Landmarker", "heading"))
        title.addStretch()
        self.face_import = button("Nhập tệp", "folder")
        self.face_import.setAccessibleName("Nhập tệp điểm mốc")
        title.addWidget(self.face_import)
        self.face_download = button("Tải bộ điểm mốc", "download")
        title.addWidget(self.face_download)
        box.addLayout(title)
        self.face_status = label("", "hint", True)
        box.addWidget(self.face_status)
        root.addWidget(face)
        tip, box = panel()
        box.addWidget(label("Giới hạn ngôn ngữ", "heading"))
        self.limit = label("", "hint", True)
        box.addWidget(self.limit)
        self.instructions = label("", "hint", True)
        box.addWidget(self.instructions)
        root.addWidget(tip)
        root.addStretch()
        self.locked = False
        self.active_id = ""
        self.select.currentIndexChanged.connect(self.refresh)

    def configure(self, cfg: Settings):
        self.active_id = cfg.model
        if not choose(self.select, cfg.model):
            self.select.setCurrentIndex(0)
        self.refresh()

    def refresh(self, *_):
        key = self.select.currentData()
        model = self.catalogue.models.get(key)
        self.active.setText("Đang chọn" if key == self.active_id else "Chưa chọn")
        self.details.setText(f"{locale(model.language)}   ·   {model.size / 1e6:.1f} MB   ·   "
                             f"{model.tokens:,} token   ·   {model.runtime}" if model else
                             "Theo dõi và đo chuyển động môi. Không chuyển hình ảnh thành lời.")
        status = model.status(self.catalogue.root) if model else "Không cần trọng số nhận diện."
        self.status.setText(status)
        self.license.setText(model.license if model else "")
        self.source.setText(model.source if model else "")
        self.license.setVisible(bool(model))
        self.source.setVisible(bool(model))
        self.select.setEnabled(not self.locked)
        self.apply.setEnabled(not self.locked and self.active_id != key)
        self.face_download.setEnabled(not self.locked)
        self.face_import.setEnabled(not self.locked)
        self.download.setEnabled(not self.locked and key in {EN_ID, VI_ID})
        self.import_file.setEnabled(not self.locked and bool(model))
        self.verify.setEnabled(not self.locked and bool(model))
        try:
            FACE.check(self.catalogue.root, full=False)
            face_text = "Có tệp cục bộ"
        except (ModelError, OSError) as exc:
            face_text = str(exc)
        self.face_status.setText(f"{face_text}   ·   {FACE.size / 1e6:.2f} MB   ·   CPU   ·   478 điểm mỗi mặt")
        vi = any(m.language == "vi" for m in self.catalogue.models.values())
        self.limit.setText(("Chưa có mô hình chỉ dùng hình ảnh được xác minh cho tiếng Việt. " if not vi else "")
                           + "Thanh điệu và nhiều âm vị có thể trông giống nhau trên môi. "
                           "Giao diện tiếng Việt không thay đổi ngôn ngữ của mô hình.")
        self.instructions.setText("Để nhập, đặt cùng thư mục các tệp " + ", ".join(a.name for a in model.files)
                                  + ". Chỉ nhận đúng SHA-256 đã đăng ký." if model else
                                  "Chọn mô hình để xem các tệp cần nhập.")

    def lock(self, locked: bool):
        if locked != self.locked:
            status = self.status.text()
            self.locked = locked
            self.refresh()
            if status.startswith(("Đúng SHA-256", "Không nạp được")):
                self.status.setText(status)


def _form(title, symbol):
    card, box = panel(17, 13)
    heading = row()
    heading.addWidget(glyph(symbol))
    heading.addWidget(label(title, "heading"))
    heading.addStretch()
    box.addLayout(heading)
    form = QFormLayout()
    form.setSpacing(10)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    box.addLayout(form)
    box.addStretch()
    return card, form


class Preferences(QWidget):
    def __init__(self, catalogue: Catalogue):
        super().__init__()
        self.catalogue = catalogue
        root = column(self, gap=14)
        cards = QGridLayout()
        cards.setSpacing(14)
        camera, form = _form("Nguồn camera", "camera")
        self.camera = combo()
        self.resolution = combo({k: k for k in RESOLUTIONS})
        self.fps = combo({k: f"{k} FPS" for k in FPS})
        self.quality = combo(QUALITY)
        form.addRow("Thiết bị", self.camera)
        form.addRow("Kích thước", self.resolution)
        form.addRow("Tốc độ", self.fps)
        form.addRow("Xử lý", self.quality)
        cards.addWidget(camera, 0, 0)

        ai, form = _form("Nhận diện", "model")
        self.model = combo(model_choices(catalogue))
        self.language = combo()
        self.backend = combo(BACKENDS)
        self.decoder = combo(DECODERS)
        self.short_phrases = QCheckBox("Ưu tiên câu ngắn")
        form.addRow("Mô hình", self.model)
        form.addRow("Ngôn ngữ", self.language)
        form.addRow("Thiết bị", self.backend)
        form.addRow("Giải mã", self.decoder)
        form.addRow(self.short_phrases)
        self.message = label("", "hint", True)
        form.addRow(self.message)
        cards.addWidget(ai, 0, 1)
        root.addLayout(cards)
        display, box = panel(17, 12)
        title = row()
        title.addWidget(glyph("settings"))
        title.addWidget(label("Hiển thị và lưu trữ", "heading"))
        title.addStretch()
        box.addLayout(title)
        line = row(gap=18)
        line.addWidget(label("Giao diện", "muted"))
        self.theme = combo(THEMES)
        self.landmarks = QCheckBox("Điểm mốc khuôn mặt")
        self.chart = QCheckBox("Biểu đồ")
        line.addWidget(self.theme, 1)
        line.addWidget(self.landmarks)
        line.addWidget(self.chart)
        box.addLayout(line)
        box.addWidget(rule())
        folder = row()
        self.folder = QLineEdit()
        self.folder.setPlaceholderText("Mặc định trong .runtime/data của dự án")
        self.folder.setClearButtonEnabled(True)
        self.folder.setAccessibleName("Thư mục lưu dữ liệu")
        self.pick = button("Chọn thư mục", "folder")
        self.pick.clicked.connect(self.browse)
        folder.addWidget(self.folder, 1)
        folder.addWidget(self.pick)
        box.addLayout(folder)
        box.addWidget(label("Lịch sử và thư mục gợi ý khi xuất. Đổi thư mục không di chuyển dữ liệu đã lưu.",
                            "hint", True))
        root.addWidget(display)
        root.addWidget(label("Camera có thể tự chọn mức gần nhất. DirectML dùng cho ONNX tiếng Anh và "
                             "chuyển về CPU nếu không khả dụng. SO17 dùng CPU.", "hint", True))
        footer = row()
        self.defaults = button("Khôi phục mặc định", "refresh")
        self.save = button("Lưu cài đặt", "save", "primary")
        footer.addWidget(self.defaults)
        footer.addStretch()
        footer.addWidget(self.save)
        root.addLayout(footer)
        root.addStretch()
        self.model.currentIndexChanged.connect(self.languages)
        self.language.currentIndexChanged.connect(self.change_language)

    def languages(self, *_):
        selected = self.catalogue.models.get(self.model.currentData())
        previous = self.language.currentData() or "vi"
        with QSignalBlocker(self.language):
            self.language.clear()
            if selected:
                self.language.addItem(locale(selected.language), selected.language)
                for code, name in LANGUAGES.items():
                    if selected.language != code:
                        self.language.addItem(name, code)
            else:
                self.language.addItem("Không áp dụng", previous)
        self.language.setEnabled(bool(selected))
        self.short_phrases.setEnabled(bool(selected))
        self.backend.setEnabled(bool(selected and selected.id != VI_ID))
        self.decoder.setEnabled(bool(selected and selected.id == VI_ID))
        if not self.decoder.isEnabled():
            choose(self.decoder, "ctc")
        if selected and selected.id == VI_ID:
            choose(self.backend, "cpu")
        self.language_message()

    def change_language(self, *_):
        code = self.language.currentData()
        if self.model.currentData() != MOTION_ONLY:
            for i in range(self.model.count()):
                model = self.catalogue.models.get(self.model.itemData(i))
                if model and model.language == code:
                    try:
                        model.check(self.catalogue.root, full=False)
                    except (ModelError, OSError):
                        continue
                    self.model.setCurrentIndex(i)
                    break
        self.language_message()

    def language_message(self, *_):
        model = self.catalogue.models.get(self.model.currentData())
        if not model:
            text, role = "Chỉ phân tích môi, không tạo lời.", "hint"
        elif self.language.currentData() != model.language:
            text, role = "Mở Kho mô hình để thêm hoặc kiểm tra mô hình cho ngôn ngữ đã chọn.", "warning"
        elif model.id == VI_ID:
            text, role = "Tiếng Việt · PyTorch trên CPU. Dùng bản thử nghiệm cục bộ.", "hint"
        else:
            text, role = model.license, "hint"
        self.message.setText(text)
        set_role(self.message, role)

    def populate(self, cfg: Settings, cameras: list[str]):
        set_cameras(self.camera, cameras, cfg.camera)
        for widget, value in ((self.resolution, cfg.resolution), (self.fps, cfg.fps),
                              (self.quality, cfg.quality), (self.backend, cfg.backend),
                              (self.theme, cfg.theme)):
            choose(widget, value)
        with QSignalBlocker(self.model):
            if not choose(self.model, cfg.model):
                choose(self.model, MOTION_ONLY)
        self.languages()
        with QSignalBlocker(self.language):
            if self.model.currentData() == MOTION_ONLY:
                self.language.setItemData(0, cfg.language)
            choose(self.language, cfg.language)
        self.language_message()
        self.short_phrases.setChecked(cfg.short_phrases)
        if self.decoder.isEnabled():
            choose(self.decoder, cfg.decoder)
        self.landmarks.setChecked(cfg.landmarks)
        self.chart.setChecked(cfg.chart)
        self.folder.setText(cfg.folder)

    def values(self) -> Settings:
        model = self.model.currentData()
        language = self.language.currentData()
        if model != MOTION_ONLY:
            self.catalogue.require(model, language)
        return Settings(camera=self.camera.currentData(), resolution=self.resolution.currentData(),
                        fps=self.fps.currentData(), quality=self.quality.currentData(),
                        model=model, language=language, backend=self.backend.currentData(),
                        decoder=self.decoder.currentData(), short_phrases=self.short_phrases.isChecked(),
                        landmarks=self.landmarks.isChecked(), chart=self.chart.isChecked(),
                        theme=self.theme.currentData(), folder=self.folder.text().strip())

    def browse(self):
        path = QFileDialog.getExistingDirectory(self, "Chọn thư mục lưu dữ liệu", self.folder.text())
        if path:
            self.folder.setText(path)


class Diagnostics(QWidget):
    def __init__(self):
        super().__init__()
        root = column(self, gap=14)
        top = row()
        top.addWidget(label("Thư viện, phần cứng và tính toàn vẹn của mô hình", "muted", True), 1)
        self.scan = button("Kiểm tra lại", "refresh")
        top.addWidget(self.scan)
        root.addLayout(top)
        self.grid = table(("Thành phần", "Kết quả kiểm tra"), 1, 300)
        self.grid.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.grid.setColumnWidth(0, 235)
        root.addWidget(self.grid, 1)
        root.addWidget(label("Chẩn đoán chỉ đọc thông tin cục bộ, không kích hoạt camera hoặc tải tệp. "
                             "Kiểm tra khả năng nạp trong Kho mô hình.", "hint", True))

    def fill(self, rows):
        self.grid.setRowCount(len(rows))
        for i, pair in enumerate(rows):
            table_row(self.grid, i, *pair)
