"""Reusable desktop instruments. Charts draw only observations from the current task."""
from __future__ import annotations

from collections import deque
from html import escape
import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFrame, QHBoxLayout, QHeaderView,
                               QLabel, QPushButton, QScrollArea, QSizePolicy, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from .theme import DARK, icon
from ..transport import Preview

CENTER = Qt.AlignmentFlag.AlignCenter
RIGHT = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
HORIZONTAL = Qt.Orientation.Horizontal
EXPAND = QSizePolicy.Policy.Expanding


def row(parent=None, gap=10, pad=0):
    layout = QHBoxLayout(parent)
    layout.setContentsMargins(pad, pad, pad, pad)
    layout.setSpacing(gap)
    return layout


def column(parent=None, gap=10, pad=0):
    layout = QVBoxLayout(parent)
    layout.setContentsMargins(pad, pad, pad, pad)
    layout.setSpacing(gap)
    return layout


def panel(pad=18, gap=10, soft=False):
    card = QFrame()
    card.setObjectName("soft" if soft else "panel")
    return card, column(card, gap, pad)


def label(text="", role="", wrap=False) -> QLabel:
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setProperty("role", role)
    widget.setWordWrap(wrap)
    if wrap:
        widget.setMinimumWidth(20)
    return widget


def set_role(widget: QLabel, role: str):
    if widget.property("role") != role:
        widget.setProperty("role", role)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()


def glyph(name: str, size=20):
    widget = label()
    widget.setFixedSize(size, size)
    widget.setProperty("glyph", name)
    widget.setProperty("glyphSize", size)
    widget.setPixmap(icon(name, DARK.accent).pixmap(size, size))
    return widget


def button(text: str, glyph_name="", kind="", *, hint="") -> QPushButton:
    widget = QPushButton((" " if text and glyph_name else "") + text)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.setProperty("kind", kind)
    widget.setProperty("glyph", glyph_name)
    widget.setIconSize(QSize(17, 17))
    if hint:
        widget.setToolTip(hint)
    widget.setAccessibleName(text or hint)
    return widget


class Dropdown(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(self.palette().text().color(), 1.5))
        center = QPointF(self.width() - 15, self.height() / 2)
        painter.drawPolyline(QPolygonF([center + QPointF(-4, -2), center + QPointF(0, 2),
                                        center + QPointF(4, -2)]))
        painter.end()

    def wheelEvent(self, event):
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


def combo(items: dict | None = None) -> QComboBox:
    widget = Dropdown()
    widget.setMinimumContentsLength(5)
    widget.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    widget.setSizePolicy(EXPAND, QSizePolicy.Policy.Fixed)
    if items:
        for key, text in items.items():
            widget.addItem(text, key)
    return widget


def choose(widget: QComboBox, value) -> bool:
    index = widget.findData(value)
    if index == -1:
        return False
    widget.setCurrentIndex(index)
    return True


def rule():
    line = QFrame()
    line.setObjectName("rule")
    line.setFixedHeight(1)
    return line


def scroll(page):
    view = QScrollArea()
    view.setWidgetResizable(True)
    view.setWidget(page)
    view.setFrameShape(QFrame.Shape.NoFrame)
    view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    return view


def table(headings: tuple[str, ...], expand: int, min_height=175):
    widget = QTableWidget(0, len(headings))
    widget.setHorizontalHeaderLabels(headings)
    header = widget.horizontalHeader()
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    header.setResizeContentsPrecision(80)
    header.setSectionResizeMode(expand, QHeaderView.ResizeMode.Stretch)
    widget.verticalHeader().hide()
    widget.verticalHeader().setDefaultSectionSize(39)
    widget.setShowGrid(False)
    widget.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    widget.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    widget.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    widget.setMinimumHeight(min_height)
    widget.setAlternatingRowColors(True)
    widget.setWordWrap(False)
    return widget


def safe_tip(text: str) -> str:
    # Tooltips can interpret markup, even when cell text is plain.
    return "<qt>" + escape(text).replace("\n", "<br>") + "</qt>" if text else ""


def table_row(grid: QTableWidget, index: int, *values):
    if index >= grid.rowCount():
        grid.setRowCount(index + 1)
    for column_index, text in enumerate(values):
        item = QTableWidgetItem(str(text).replace("\n", "  "))
        item.setToolTip(safe_tip(str(text)))
        grid.setItem(index, column_index, item)


def number(value, suffix="", places=1) -> str:
    if value is None or not math.isfinite(value):
        return "—"
    return f"{value:.{places}f}{suffix}"


class Metric(QFrame):
    def __init__(self, title: str, note: str = ""):
        super().__init__()
        self.setObjectName("panel")
        box = column(self, 5, 15)
        box.addWidget(label(title, "hint"))
        self.value = label("—", "number")
        self.value.setMinimumWidth(40)
        self.value.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        box.addWidget(self.value)
        self.note = label(note, "detail", True)
        if note:
            box.addWidget(self.note)
        self.setSizePolicy(EXPAND, QSizePolicy.Policy.Preferred)

    def set(self, text):
        self.value.setText(text)
        self.value.setToolTip(text)


class Chart(QWidget):
    """Timestamped line series, with gaps at missing data."""
    def __init__(self, unit="MAR", window_ms=10_000):
        super().__init__()
        self.values = deque(maxlen=650)
        self.unit = unit
        self.window_ms = window_ms
        self.colors = DARK
        self.setMinimumSize(170, 96)
        self.setSizePolicy(EXPAND, EXPAND)

    def append(self, when: float, value: float | None):
        if self.values and when < self.values[-1][0]:
            self.values.clear()
        self.values.append((when, value))
        while self.values and when - self.values[0][0] > self.window_ms:
            self.values.popleft()
        self.update()

    def reset(self):
        self.values.clear()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = self.colors
        rect = QRectF(34, 10, self.width() - 42, self.height() - 32)
        values = [v for _, v in self.values if v is not None]
        step = 0.1 if self.unit == "MAR" else 10
        maximum = max(step * 3, math.ceil(max(values, default=0) / step) * step)
        font = QFont("Consolas")
        font.setPixelSize(11)
        painter.setFont(font)
        for i in range(4):
            y = rect.bottom() - rect.height() * i / 3
            painter.setPen(QColor(palette.line))
            painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            painter.setPen(QColor(palette.dim))
            text = f"{maximum * i / 3:.2f}" if step < 1 else f"{maximum * i / 3:.0f}"
            painter.drawText(QRectF(0, y - 9, 28, 18), RIGHT, text)
        for i in range(6):
            x = rect.left() + i * rect.width() / 5
            painter.setPen(QColor(palette.line))
            painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
        painter.setPen(QColor(palette.dim))
        painter.drawText(QRectF(rect.left(), rect.bottom() + 4, 70, 16), Qt.AlignmentFlag.AlignLeft,
                         f"−{self.window_ms // 1000} s")
        painter.drawText(QRectF(rect.right() - 55, rect.bottom() + 4, 55, 16), RIGHT, "0 s")
        if not values:
            painter.drawText(rect, CENTER, "Chờ dữ liệu")
        else:
            now = self.values[-1][0]
            path = QPainterPath()
            previous, point = None, None
            for t, v in self.values:
                if v is None:
                    previous = None
                    continue
                point = QPointF(rect.right() - (now - t) / self.window_ms * rect.width(),
                                rect.bottom() - v / maximum * rect.height())
                if previous is None or t - previous > self.window_ms / 12:
                    path.moveTo(point)
                else:
                    path.lineTo(point)
                previous = t
            painter.setPen(QPen(QColor(palette.accent), 1.8))
            painter.drawPath(path)
            if previous is not None:
                painter.setBrush(QColor(palette.accent))
                painter.drawEllipse(point, 2.5, 2.5)
        painter.end()


class Feed(QWidget):
    """Aspect-correct RGB preview, landmark groups and mouth magnifier."""
    def __init__(self, mouth=False, empty="Chưa có hình ảnh", glyph_name="camera"):
        super().__init__()
        self.mouth, self.empty, self.glyph_name = mouth, empty, glyph_name
        self.frame = QImage()
        self.details = {}
        self.caption = ""
        self.colors = DARK
        self.show_landmarks = True
        self.setMinimumSize(160, 110 if mouth else 218)
        self.setSizePolicy(EXPAND, EXPAND)

    def draw(self, preview: Preview):
        data = preview.crop if self.mouth else preview.rgb
        if data:
            if self.mouth:
                self.frame = QImage(data, 88, 88, 88, QImage.Format.Format_Grayscale8).copy()
            else:
                self.frame = QImage(data, preview.width, preview.height, preview.width * 3,
                                    QImage.Format.Format_RGB888).copy()
        else:
            self.frame = QImage()
        self.details = preview.info.get("tracking", {})
        self.update()

    def reset(self):
        self.frame = QImage()
        self.details = {}
        self.caption = ""
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(rect, 10, 10)
        p.setClipPath(clip)
        p.fillRect(rect, QColor("#060c13"))
        if self.frame.isNull():
            center = rect.center()
            p.setPen(QPen(QColor("#0e1d29"), 1))
            for x in range(self.width() // 2 % 32, self.width(), 32):
                p.drawLine(x, 0, x, self.height())
            for y in range(self.height() // 2 % 32, self.height(), 32):
                p.drawLine(0, y, self.width(), y)
            pix = icon(self.glyph_name, "#6c8b9e").pixmap(36, 36)
            p.drawPixmap(round(center.x() - 18), round(center.y() - 35), pix)
            p.setPen(QColor("#9bb2c4"))
            p.drawText(rect.adjusted(4, 41, -4, 0), CENTER, self.empty)
        else:
            scale = min(self.width() / self.frame.width(), self.height() / self.frame.height())
            w, h = self.frame.width() * scale, self.frame.height() * scale
            dest = QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)
            p.drawImage(dest, self.frame)
            if not self.mouth and self.show_landmarks:
                p.save()
                p.translate(dest.topLeft())
                p.setClipRect(QRectF(0, 0, w, h))
                color = QColor("#41f2e7" if self.details.get("usable") else "#ffbf70")
                p.setPen(QPen(color, 2))
                for x1, y1, x2, y2 in self.details.get("boxes", []):
                    for x, dx in ((x1, 1), (x2, -1)):
                        for y, dy in ((y1, 1), (y2, -1)):
                            start = QPointF(x * scale, y * scale)
                            p.drawLine(start, start + QPointF(13 * dx, 0))
                            p.drawLine(start, start + QPointF(0, 13 * dy))
                for group, pairs in enumerate(self.details.get("points", [])):
                    points = QPolygonF([QPointF(x * scale, y * scale) for x, y in pairs])
                    if group < 2:
                        p.setPen(QPen(color, 1.4))
                        p.drawPolygon(points)
                    p.setPen(QPen(QColor("#f4fcff"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    p.drawPoints(points)
                p.restore()
            if not self.mouth and self.caption:
                font = QFont("Segoe UI")
                font.setPixelSize(max(13, min(23, int(self.width() / 40))))
                font.setBold(True)
                p.setFont(font)
                area = rect.adjusted(18, 4, -18, -12)
                flags = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom | Qt.TextFlag.TextWordWrap
                bounds = p.boundingRect(area, flags, self.caption)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(0, 0, 0, 184))
                p.drawRoundedRect(bounds.adjusted(-8, -4, 8, 4), 5, 5)
                p.setPen(QColor("#ffffff"))
                p.drawText(area, flags, self.caption)
        p.end()


class SignalArt(QWidget):
    """Static decorative lab mark, independent of all measurements."""
    def __init__(self):
        super().__init__()
        self.colors = DARK
        self.setSizePolicy(EXPAND, EXPAND)
        self.setMinimumSize(180, 125)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(self.colors.accent)
        p.translate(self.rect().center())
        scale = min(self.width() / 312, self.height() / 178)
        p.scale(scale, scale)
        p.setPen(QPen(QColor(self.colors.line), 1))
        for x in range(-144, 145, 18):
            for y in range(-72, 73, 18):
                p.drawPoint(x, y)
        for sx in (-1, 1):
            for sy in (-1, 1):
                p.setPen(QPen(color, 1.6))
                p.drawLine(126 * sx, 64 * sy, 110 * sx, 64 * sy)
                p.drawLine(126 * sx, 64 * sy, 126 * sx, 48 * sy)
        for i in range(11):
            r = i / 10
            path = QPainterPath(QPointF(-100, 0))
            path.cubicTo(-72, -6, -34, -52 * r, 0, -24 * r)
            path.cubicTo(34, -52 * r, 72, -6, 100, 0)
            path.cubicTo(35, 56 * r, -35, 56 * r, -100, 0)
            color.setAlpha(60 + i * 15)
            p.setPen(QPen(color, 1.1))
            p.drawPath(path)
        for x, y in ((-100, 0), (100, 0), (0, -24), (0, 42), (-39, -32), (39, -32)):
            p.setBrush(color)
            p.drawEllipse(QPointF(x, y), 3, 3)
        p.end()
