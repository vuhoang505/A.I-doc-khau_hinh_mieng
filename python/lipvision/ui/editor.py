"""Editable, timestamped captions and intentionally saved text history."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QSizePolicy, QWidget

from .widgets import button, column, combo, label, number, panel, row, safe_tip, table, table_row
from ..history import Entry
from ..subtitles import Cue, FORMATS, parse_time, timestamp


class CueDialog(QDialog):
    def __init__(self, parent, cue: Cue | None, at: int = 0):
        super().__init__(parent)
        self.setWindowTitle("Chỉnh sửa phụ đề" if cue else "Thêm phụ đề")
        self.resize(565, 340)
        self.original = cue
        self.value = None
        root = column(self, gap=15, pad=20)
        timing = row()
        self.start = QLineEdit(timestamp(cue.start_ms if cue else at))
        self.end = QLineEdit(timestamp(cue.end_ms if cue else at + 2000))
        timing.addWidget(label("Bắt đầu", "hint"))
        timing.addWidget(self.start)
        timing.addWidget(label("Kết thúc", "hint"))
        timing.addWidget(self.end)
        root.addLayout(timing)
        self.text = QPlainTextEdit()
        self.text.setPlainText(cue.text if cue else "")
        self.text.setPlaceholderText("Nhập nội dung…")
        root.addWidget(self.text, 1)
        if cue and cue.original:
            root.addWidget(label("Bản gốc của mô hình", "accent"))
            raw = label(cue.original, "muted", True)
            raw.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            root.addWidget(raw)
            if cue.alternatives:
                choices = row()
                choices.addWidget(label("Phương án khác", "hint"))
                self.suggestions = combo()
                self.suggestions.setAccessibleName("Phương án khác do mô hình đề xuất")
                self.suggestions.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
                self.suggestions.addItem("Chọn để điền vào ô sửa…")
                for option in cue.alternatives:
                    self.suggestions.addItem(option, option)
                self.suggestions.activated.connect(self.use_suggestion)
                choices.addWidget(self.suggestions, 1)
                root.addLayout(choices)
        self.warning = label("", "warning", True)
        root.addWidget(self.warning)
        controls = row()
        controls.addStretch()
        cancel = button("Hủy")
        save = button("Áp dụng", "check", "primary")
        save.setDefault(True)
        cancel.clicked.connect(self.reject)
        save.clicked.connect(self.commit)
        controls.addWidget(cancel)
        controls.addWidget(save)
        root.addLayout(controls)

    def use_suggestion(self, index: int):
        value = self.suggestions.itemData(index)
        if value:
            self.text.setPlainText(value)
            self.suggestions.setCurrentIndex(0)

    def commit(self):
        try:
            args = parse_time(self.start.text()), parse_time(self.end.text()), self.text.toPlainText()
            self.value = self.original.edit(*args) if self.original else Cue(*args)
        except ValueError as exc:
            self.warning.setText(str(exc))
            return
        self.accept()


class Editor(QWidget):
    def __init__(self):
        super().__init__()
        root = column(self, gap=12)
        controls = row(gap=8)
        self.add = button("Thêm", "plus")
        self.edit = button("Sửa", "edit")
        self.restore = button("Bản gốc", "refresh", hint="Khôi phục cả lời và mốc thời gian gốc")
        self.delete = button("Xóa", "trash", "danger")
        self.jump = button("Đến đoạn", "play")
        self.import_file = button("Mở JSON", "folder", hint="Mở lại bản phụ đề LIPVISION đã xuất")
        self.count = label("0 đoạn", "hint")
        for widget in (self.add, self.edit, self.restore, self.delete, self.jump):
            controls.addWidget(widget)
        controls.addStretch()
        controls.addWidget(self.count)
        root.addLayout(controls)
        self.grid = table(("Bắt đầu", "Kết thúc", "Nội dung", "Nguồn"), 2, 200)
        self.grid.setAccessibleName("Danh sách phụ đề")
        root.addWidget(self.grid, 1)
        detail, box = panel(15, 7)
        header = row()
        header.addWidget(label("Đối chiếu bản gốc", "heading"))
        header.addStretch()
        self.score = label("", "mono")
        header.addWidget(self.score)
        box.addLayout(header)
        self.raw = label("Chọn một dòng để xem văn bản gốc.", "muted", True)
        self.raw.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.raw.setMaximumHeight(95)
        box.addWidget(self.raw)
        self.note = label("Điểm log CTC là điểm mô hình, không phải phần trăm tin cậy.", "detail", True)
        box.addWidget(self.note)
        root.addWidget(detail)
        footer = row()
        self.copy = button("Sao chép", "copy", hint="Sao chép toàn bộ lời hiện tại")
        self.save = button("Lưu lịch sử", "save")
        self.format = combo({fmt: fmt.upper() for fmt in FORMATS})
        self.format.setAccessibleName("Định dạng phụ đề")
        self.format.setCurrentIndex(1)
        self.format.setFixedWidth(104)
        self.export = button("Xuất tệp", "download", "primary")
        footer.addWidget(self.copy)
        footer.addWidget(self.save)
        footer.addWidget(self.import_file)
        footer.addStretch()
        footer.addWidget(self.format)
        footer.addWidget(self.export)
        root.addLayout(footer)
        root.addWidget(label("TXT chứa lời hiện tại. SRT và VTT có mốc thời gian. "
                             "JSON giữ cả nội dung gốc và các chỉnh sửa.", "hint", True))
        self.cues: list[Cue] = []
        self.linked = self.linkable = False
        self.locked = False
        self.grid.itemSelectionChanged.connect(self.selection)
        self.selection()

    def fill(self, cues: list[Cue], selected: int | None = None, append=False):
        first = self.grid.rowCount() if append and self.cues is cues and (
            self.grid.rowCount() == len(cues) - 1) else 0
        self.cues = cues
        if selected is None:
            selected = self.grid.currentRow()
        self.grid.blockSignals(True)
        try:
            self.grid.setRowCount(len(cues))
            for i in range(first, len(cues)):
                cue = cues[i]
                table_row(self.grid, i, timestamp(cue.start_ms), timestamp(cue.end_ms), cue.text, cue.source)
                if i and cue.start_ms < cues[i - 1].end_ms:
                    self.grid.item(i, 0).setToolTip("Chồng lấn thời gian với đoạn trước.")
            if cues:
                self.grid.selectRow(min(len(cues) - 1, max(0, selected)))
        finally:
            self.grid.blockSignals(False)
        self.count.setText(f"{len(cues)} đoạn")
        self.selection()

    def selection(self):
        i = self.grid.currentRow()
        selected = self.cues[i] if 0 <= i < len(self.cues) else None
        for control in (self.edit, self.delete):
            control.setEnabled(bool(selected) and not self.locked)
        self.add.setEnabled(not self.locked)
        self.import_file.setEnabled(not self.locked)
        self.restore.setEnabled(bool(selected and selected.edited) and not self.locked)
        self.jump.setText(" Gắn video" if self.linkable else " Đến đoạn")
        self.jump.setToolTip("Gắn phụ đề với video đang chọn trong phiên này." if self.linkable else
                             "Tua đến dòng được chọn trong video.")
        self.jump.setEnabled(bool(selected) and (self.linked or self.linkable) and not self.locked)
        for widget in (self.copy, self.save, self.export):
            widget.setEnabled(bool(self.cues))
        self.score.clear()
        if selected and selected.original is not None:
            self.raw.setText(selected.original)
            self.raw.setToolTip(safe_tip(selected.original))
            kind = {"joint_log_score_per_token": "log kết hợp",
                    "ctc_context_score": "CTC + ngữ cảnh",
                    "ctc_sequence_logp": "log chuỗi CTC"}.get(selected.score_kind, "log CTC")
            self.score.setText(f"{kind}  {number(selected.score, places=3)}")
            self.note.setText(f"{timestamp(selected.original_start_ms)} – {timestamp(selected.original_end_ms)}"
                              f"   ·   {selected.model}   ·   {selected.language.upper()}   ·   "
                              "Điểm thô, không phải xác suất đúng."
                              + (f"  Có {len(selected.alternatives)} phương án khác trong mục Sửa."
                                 if selected.alternatives else "")
                              + ("  Kết thúc tác vụ để sửa." if self.locked else ""))
        else:
            self.raw.setText("Dòng nhập tay không có kết quả mô hình." if selected
                             else "Chưa có phụ đề. Có thể thêm thủ công hoặc phân tích một video.")
            self.raw.setToolTip("")
            self.note.setText("Điểm log CTC chỉ có khi mô hình phát ra token.")


class HistoryPage(QWidget):
    def __init__(self):
        super().__init__()
        root = column(self, gap=14)
        heading = row()
        heading.addWidget(label("Các phiên đã chủ động lưu trên máy", "muted", True), 1)
        self.refresh = button("Làm mới", "refresh")
        heading.addWidget(self.refresh)
        root.addLayout(heading)
        self.grid = table(("Ngày lưu", "Tên phiên", "Số đoạn"), 1, 280)
        root.addWidget(self.grid, 1)
        controls = row()
        self.open = button("Mở trong trình sửa", "text", "primary")
        self.delete = button("Xóa phiên", "trash", "danger")
        self.clear = button("Xóa tất cả", "trash", "danger")
        controls.addWidget(self.open)
        controls.addWidget(self.delete)
        controls.addStretch()
        controls.addWidget(self.clear)
        root.addLayout(controls)
        self.note = label("", "hint", True)
        root.addWidget(self.note)
        self.entries = []
        self.grid.itemSelectionChanged.connect(self.selection)
        self.locked = False
        self.selection()

    def fill(self, entries: list[Entry]):
        self.entries = entries
        self.grid.setRowCount(len(entries))
        for i, entry in enumerate(entries):
            table_row(self.grid, i, entry.created.replace("T", " ")[:19], entry.title, entry.count)
        if entries:
            self.grid.selectRow(0)
        self.note.setText(("Chưa có phiên nào. Dùng Lưu lịch sử trong Phụ đề để giữ lại văn bản."
                           if not entries else "Chỉ lưu lời, mốc thời gian và thông tin mô hình. "
                           "Xóa lịch sử không ảnh hưởng tới tệp đã xuất."))
        self.selection()

    def selection(self):
        selected = 0 <= self.grid.currentRow() < len(self.entries)
        self.open.setEnabled(selected and not self.locked)
        self.delete.setEnabled(selected)
        self.clear.setEnabled(bool(self.entries))
